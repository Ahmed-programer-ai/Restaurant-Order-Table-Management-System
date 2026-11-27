# Restaurant Order & Table Management System

نظام ويب لإدارة الطلبات والطاولات وقائمة الطعام. المشروع يطبق هياكل البيانات المطلوبة ضمن وظائف حقيقية، باستخدام Vanilla JavaScript وFlask وSQLite.

## المتطلبات

- Python 3.9 أو أحدث
- متصفح حديث

## التشغيل على Windows

من مجلد المشروع:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r backend\requirements.txt
py backend\app.py
```

افتح <http://127.0.0.1:5000>. تُنشأ قاعدة البيانات `backend\restaurant.db` والبيانات الأولية تلقائياً عند أول تشغيل. لإيقاف الخادم اضغط `Ctrl+C`.

تشغيل الاختبارات:

```powershell
py -m unittest discover -s backend\tests -v
```

## البنية

```text
backend/
  app.py
  database.py
  requirements.txt
  data_structures/
    array.py
    linked_list.py
    stack.py
    queue.py
    priority_queue.py
    tree.py
    graph.py
  tests/
frontend/
  index.html
  orders.html
  tables.html
  menu.html
  css/style.css
  js/
```

يخدم Flask ملفات الواجهة والـREST API من أصل واحد، لذلك لا يلزم إعداد CORS. قاعدة SQLite هي مصدر البيانات الدائم؛ وعند تشغيل الخادم تُحمّل الطلبات وسجل التراجع إلى هياكل الذاكرة. العمليات التي تغيّر الطلبات تحفظ التغيير وسجل Undo في معاملة قاعدة بيانات، ثم يعاد بناء القوائم التشغيلية.

## هياكل البيانات المستخدمة

- **Array:** قوائم Python العادية للبيانات المرسلة إلى الواجهة، مثل المنتجات والطاولات وعناصر الرسم البياني. الوصول بالفهرس `O(1)`، والبحث الخطي `O(n)`.
- **Linked List:** `LinkedList` المخصصة في `linked_list.py` تحتفظ بالطلبات؛ تدعم الإضافة والبحث والحذف والاجتياز. الإضافة للنهاية `O(1)` بفضل `tail`، والبحث والحذف `O(n)`.
- **Stack:** `Stack` في `stack.py` يسجل تغييرات الطلبات، بما فيها الإنشاء والتعديل والحذف، ويسمح بتنفيذ `Undo` بترتيب LIFO. Push/Pop/Peek كل منها `O(1)`. السجل محفوظ أيضاً في SQLite ويعاد تحميله عند التشغيل.
- **Queue:** `Queue` في `queue.py` تطبق FIFO للطلبات العادية المنتظرة باستخدام عقد ومؤشري `front` و`rear`. Enqueue/Dequeue `O(1)`.
- **Priority Queue:** `PriorityQueue` في `priority_queue.py` هي Min Heap يدوية؛ المستعجل يسبق العادي، وداخل مستوى الأولوية نفسه يُحفظ ترتيب الوصول. Push/Pop `O(log n)` وPeek `O(1)`.
- **Tree:** `CategoryTree` تبني شجرة الفئات من `menu_categories` وتنفذ البحث وPreorder traversal. الاجتياز والبحث `O(n)`.
- **Graph:** `TableGraph` يمثل الطاولات وقوائم التجاور؛ يوفر BFS وDFS وإيجاد مسار BFS. التعقيد `O(V + E)`.

## REST API مختصر

| المسار | الوظيفة |
|---|---|
| `GET /api/dashboard` | إحصاءات الطلبات والطاولات وأحدث الطلبات |
| `GET/POST /api/orders` | عرض وإنشاء الطلبات |
| `GET/PUT/DELETE /api/orders/<order_id>` | قراءة وتعديل وحذف طلب |
| `GET /api/queue` | عرض طابور FIFO العادي |
| `POST /api/queue/enqueue` | التحقق من طلب عادي معلّق وإعادة عرض الطابور |
| `POST /api/queue/dequeue` | تجهيز الطلب التالي؛ المستعجل أولاً ثم FIFO العادي |
| `GET /api/priority-queue` | عرض Heap الطلبات المستعجلة |
| `POST /api/priority-queue` | تحديد طلب معلّق كمستعجل (`{"order_id":"..."}`) |
| `POST /api/priority-queue/dequeue` | تجهيز الطلب المستعجل التالي |
| `POST /api/undo`, `GET /api/undo/history` | التراجع وعرض سجل التراجع |
| `GET/POST /api/tables`, `PUT /api/tables/<id>` | عرض وإضافة وتحديث الطاولات |
| `GET/POST /api/menu`, `PUT/DELETE /api/menu/<id>` | عرض وإضافة وتعديل وإخفاء/حذف المنتجات |
| `GET/POST /api/menu/categories` | عرض وإضافة فئات القائمة |
| `GET /api/menu/tree` | فئات القائمة بترتيب Preorder |
| `GET /api/graph` | تمثيل الرسم البياني وقائمة التجاور |
| `GET /api/graph/bfs/<start>`, `GET /api/graph/dfs/<start>` | Traversal من طاولة |
| `GET /api/graph/path/<start>/<end>` | مسار بين طاولتين |
| `POST /api/graph/edges` | إضافة ممر/اتصال ثنائي الاتجاه |

تُربط الطاولة بالطلب، ويحوّل إنشاء طلب عليها حالتها إلى `Occupied`. تحرير الطاولة يبقى إجراءً يدوياً بعد انتهاء الاستخدام، لأن تسليم الطعام لا يعني بالضرورة مغادرة الزبون. المنتجات المحذوفة لا تمحو اسم المنتج أو سعره من الطلبات التاريخية.

## اختبار الوظائف يدوياً

1. افتح Dashboard وتحقق من الإحصاءات.
2. من Orders أنشئ طلباً عادياً وآخر مستعجلاً، ثم تحقق من FIFO وMin Heap.
3. جرّب تغيير الحالة، ثم Undo، وجرب حذف طلب واستعادته.
4. من Tables بدّل حالة طاولة، وشغّل BFS/DFS والمسار، أو أضف اتصالاً بين طاولتين.
5. من Menu أضف منتجاً وفئة، ثم عدّل المنتج أو أخفه.
6. أعد تشغيل Flask وتأكد من بقاء الطلبات والبيانات وسجل التراجع.

## ملاحظات تشغيلية

- هذا مشروع تعليمي محلي، ولا يتضمن تسجيل دخول أو صلاحيات مستخدمين.
- الأسعار والكمية والتحقق من الكيانات تتم في Backend؛ لا يعتمد الخادم على الإجمالي المرسل من المتصفح.
- المعرف العام للطلب عشوائي وفريد، فيما يستخدم SQLite معرّفاً داخلياً للعلاقات.
- فئات Menu Tree، وروابط Table Graph محفوظة في SQLite كي تبقى بعد إعادة التشغيل.
