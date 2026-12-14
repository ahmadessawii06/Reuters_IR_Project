"""Offline GeoNames city lookup + country centroids; no network geocoding."""
import re
import unicodedata
import json
from collections import defaultdict, Counter
from pathlib import Path

ALIASES={'usa':'US','us':'US','u s':'US','u s a':'US','united states':'US','america':'US','uk':'GB','u k':'GB','britain':'GB','great britain':'GB','england':'GB','scotland':'GB','wales':'GB','west germany':'DE','east germany':'DE','ussr':'RU','soviet union':'RU','zaire':'CD','burma':'MM','south korea':'KR','north korea':'KP','czechoslovakia':'CZ','yugoslavia':'RS','ivory coast':'CI','cote d ivoire':'CI','hong kong':'HK','taiwan':'TW','netherlands':'NL','holland':'NL','iran':'IR','iraq':'IQ','vietnam':'VN','syria':'SY','tanzania':'TZ','venezuela':'VE','bolivia':'BO','laos':'LA','moldova':'MD','congo':'CG','democratic republic of the congo':'CD','new zealand':'NZ','south africa':'ZA','united arab emirates':'AE','uae':'AE','saudi arabia':'SA','south yemen':'YE','north yemen':'YE','bahia':'BR','kampuchea':'KH','swaziland':'SZ','trinidad tobago':'TT','us virgin islands':'VI','yemen arab republic':'YE','yemen demo republic':'YE','antigua':'AG'}
# Regions not represented in the city gazetteer; coordinates are representative, not boundaries.
REGIONS={'persian gulf':('Persian Gulf',26.0,52.0,None),'arabian gulf':('Persian Gulf',26.0,52.0,None),'bahia':('Bahia',-12.29,-41.70,'BR'),'georgia state':('Georgia',32.7,-83.3,'US'),'europe':('Europe',54.5,15.0,None),'asia':('Asia',34.0,100.0,None),'africa':('Africa',1.0,20.0,None)}

# Normalize a place name before looking it up.
def norm(s):
    s = unicodedata.normalize('NFKD', s.casefold())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r'[^\w]+', ' ', s)
    return ' '.join(s.split())


# Store a place and its coordinates in a common format.
def point(name, lat, lon, country):
    return {
        'name': name,
        'location': {'lat': float(lat), 'lon': float(lon)},
        'country': country
    }


class Gazetteer:
    def __init__(self, cache_path=None):
        import geonamescache
        from countryinfo import CountryInfo

        gc = geonamescache.GeonamesCache()
        self.countries = {}
        self.aliases = dict(ALIASES)
        self.cities = defaultdict(list)
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache = {}

        # Load the saved lookups using UTF-8 on all systems.
        if self.cache_path and self.cache_path.exists():
            try:
                self.cache = json.loads(self.cache_path.read_text(encoding='utf-8'))
            except (UnicodeDecodeError, json.JSONDecodeError):
                # An old or damaged cache can be rebuilt from the gazetteer.
                self.cache = {}

        # Load country coordinates and alternative country names.
        for v in CountryInfo().all().values():
            code = v.get('ISO', {}).get('alpha2')
            ll = v.get('latlng', [])
            if code and len(ll) == 2:
                self.countries[code] = point(v['name'], *ll, code)
                for name in [v['name'], code, *v.get('altSpellings', [])]:
                    self.aliases.setdefault(norm(name), code)

        for code, c in gc.get_countries().items():
            self.aliases.setdefault(norm(c['name']), code)

        # Keep all matching cities so that ambiguous names can be resolved.
        for c in gc.get_cities().values():
            names = set([c['name'], *c.get('alternatenames', [])])
            for name in names:
                key = norm(name)
                if len(key) >= 3:
                    self.cities[key].append(c)

    def country_code(self, s):
        return self.aliases.get(norm(s))

    def country_point(self, code):
        return self.countries.get(code)

    # Resolve a place using country context, name and population.
    def lookup(self, s, context=()):
        key = norm(s)
        context = tuple(sorted(set(x for x in context if x)))
        ck = json.dumps([key, context])
        if ck in self.cache:
            return self.cache[ck]

        result = None
        code = self.country_code(s)
        if key == 'salvador' and 'BR' in context:
            code = None

        if key == 'georgia' and 'US' in context and 'GE' not in context:
            result = point(*REGIONS['georgia state'])
        elif key in REGIONS:
            result = point(*REGIONS[key])
        elif code in self.countries:
            result = self.countries[code]
        elif key in self.cities:
            # Prefer the context country, exact name, then largest population.
            def city_priority(city):
                return (city['countrycode'] in context,
                        norm(city['name']) == key,
                        city.get('population', 0))

            city = max(self.cities[key], key=city_priority)
            result = point(city['name'], city['latitude'], city['longitude'], city['countrycode'])

        self.cache[ck] = result
        return result

    # Save lookups so the next run can reuse them.
    def flush(self):
        if self.cache_path:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.cache_path.with_suffix('.tmp')
            tmp.write_text(json.dumps(self.cache, ensure_ascii=False), encoding='utf-8')
            tmp.replace(self.cache_path)

    # Extract geographic entities recognized by spaCy.
    def extract(self, entities):
        names = []
        for entity in entities:
            if entity.label_ in ('GPE', 'LOC', 'FAC'):
                names.append(entity.text)

        context = set()
        for name in names:
            if norm(name) not in ('georgia', 'salvador'):
                context.add(self.country_code(name))

        results = []
        for name in names:
            p = self.lookup(name, context)
            if p:
                results.append({'text': name, **p})
        return results

    # Choose one representative location for a document.
    def representative(self, doc, refs, body_refs=None):
        context = {r['country'] for r in refs if r['country']}
        city = re.split(r',|\s+-\s+', doc['dateline'], maxsplit=1)[0].strip()
        # Remove the date from datelines that have no comma.
        city = re.split(r'\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b',
                        city, flags=re.I)[0].strip()

        # First choice: the dateline.
        if city:
            p = self.lookup(city, context)
            if p:
                return p['location'], 'dateline'

        # Second choice: the most frequent place in the body.
        if body_refs is None:
            body_refs = refs
        if body_refs:
            key = Counter(r['name'] for r in body_refs).most_common(1)[0][0]
            for r in body_refs:
                if r['name'] == key:
                    return r['location'], 'body_georeference'

        # Third choice: the first Reuters country label.
        if doc['places']:
            code = self.country_code(doc['places'][0])
            p = self.country_point(code)
            if p:
                return p['location'], 'country_centroid'

        return None, 'missing'
