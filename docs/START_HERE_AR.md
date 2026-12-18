# ابدأ من هون — تشغيل وفهم المشروع

المشروع محرك بحث للأخبار. طريقة التشغيل المعتمدة هنا هي Elasticsearch مباشرة على Windows. راجع README.md للتفاصيل.

1. نزّل Elasticsearch 8.17.4 Windows ZIP من الموقع الرسمي وفك الضغط في `$HOME\elasticsearch-8.17.4`.
2. افتح PowerShell في مجلد المشروع وشغّل `powershell -ExecutionPolicy Bypass -File .\setup.ps1` مرة واحدة لتجهيز Python والمكتبات والنماذج.
3. في التيرمينال الأول شغّل `powershell -ExecutionPolicy Bypass -File .\start-elasticsearch.ps1` واتركه مفتوحاً. تأكد من http://127.0.0.1:9200.
4. في التيرمينال الثاني داخل المشروع شغّل `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` ثم `.\.venv\Scripts\Activate.ps1`.
5. تأكد من وجود `data/data-project-IR.zip`، ثم شغّل `python -m ir.parser` و`python -m pytest -q`.
6. إذا لم يكن الفهرس الكامل موجوداً، شغّل `python -m ir.indexer`. تحقق من العدد 21578 عبر http://127.0.0.1:9200/reuters21578/_count. الفهرسة تعيد إنشاء الفهرس؛ لا تكررها بلا داعٍ.
7. شغّل `python -m uvicorn ir.api:app --host 127.0.0.1 --port 8000` وافتح http://127.0.0.1:8000.
8. في المرات التالية يكفي تشغيل Elasticsearch وتفعيل البيئة وتشغيل Uvicorn إذا بقي الفهرس موجوداً.
9. اتبع تعليمات التقييم في README وسجل النتائج الفعلية فقط.

## شو تفهم للمناقشة؟
- Parser: ليش latin-1 وSGML غير صالح كـ XML؟ كيف احتفظنا بالمقالات الناقصة؟
- NER: spaCy يحدد النص اللي بيمثل مكان أو تاريخ، وGeoNames يحول المكان لإحداثيات. التواريخ النسبية حسب تاريخ المقال مش تاريخ اليوم.
- Mapping: الفرق بين text وkeyword وnested وgeo_point وdense_vector؛ والـ analyzer من char filter ثم tokenizer ثم token filters.
- Indexing: bulk بدل طلب لكل مقال، وgeopoint يختار مدينة dateline أو المكان الأكثر تكراراً في النص أو مركز الدولة.
- Autocomplete: edge n-grams من 3 إلى 15 وfuzzy match للأخطاء الإملائية.
- BM25: يقيس التطابق بالكلمات، ويرفع وزن العنوان. Embedding يحول النص إلى 384 رقماً؛ cosine يقيس تشابه المعنى. Gaussian يعطي نقاطاً أعلى للأخبار القريبة زمنياً ومكانياً.
- ليش نستخدم نفس embedding model للأخبار والاستعلام؟ لأن المتجهات لازم تكون بنفس فضاء المعنى.
- ليش نطبع BM25 قبل جمعه مع cosine؟ مقياس BM25 مش محدود بنفس نطاق بقية العوامل، فنستخدم تحويل monotonic يمنع سيطرته.
- Evaluation: Precision@10 نسبة النتائج المهمة من أول 10، AP/MAP تراعي ترتيب النتائج، nDCG تستخدم درجات الصلة 0–2. لا تستعمل استعلامات الاختبار لضبط الأوزان.
- الفرق بين RAG والمشروع: المشروع يرجع مقالات مرتبة؛ ما في LLM يولد جواب.

راجع السلايدات 12–15 و17–18 و22 و30 من Week 10. كل طالب لازم يفهم الكود ويوثق استخدام AI حسب تعليمات الدكتور.
