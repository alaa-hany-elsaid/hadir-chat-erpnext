## How your team uses it

Your customers write on WhatsApp, Instagram, Messenger or your website chat. In Hadir Chat your whole team answers them from one inbox, and beside each conversation it sees that customer's sales orders, deliveries and invoices from ERPNext. When a customer asks «وين طلبي؟», the answer is already on the screen. «حاضر AI» can draft the reply from the real order and invoice, and your agent checks it and sends it.

From ERPNext, a **WhatsApp** button on the Customer, Quotation, Sales Order and Sales Invoice sends a message or an approved template to the customer's own number through Hadir Chat.

## Features

- **One inbox:** WhatsApp (official Cloud API), Instagram, Messenger and live chat, with assignment, labels, private notes and saved replies.
- **ERPNext beside every chat:** sales orders, deliveries, stock, payments and invoices for the customer in the conversation.
- **Contacts:** new and changed ERPNext customers become Hadir Chat contacts (optional).
- **Actions from the chat:** create quotations, leads and comments in ERPNext, with the employee's own permissions.
- **«حاضر AI»:** reads customers, items, stock, orders and invoices through a read-only role and drafts replies for your team.
- **Team:** each employee works with their own ERPNext permissions, only after turning the option on themselves.
- **Mobile:** the Hadir Chat app for iPhone (App Store) and Huawei phones (AppGallery).
- **Arabic first:** a complete Arabic interface with right-to-left layout, and English.

## What syncs

- **When you pair:** your site address, company name and currency, keys for the app's two technical users, and the list of system users (email, full name, enabled, user type) so Hadir Chat can match them to your team. The list is updated when users change.
- **Customers (optional):** name, phone and email of new and changed customers, sent after saving and retried every 15 minutes.
- **Change notices:** short notices that a customer, quotation, sales order, delivery note, sales invoice, payment entry or user changed, so Hadir Chat reads the latest version with its own key.
- **Health check every 15 minutes:** the Frappe, ERPNext and app versions and the list of installed apps.

## Data and privacy

- Nothing is sent before a System Manager pairs the site on purpose with a code from Hadir Chat.
- The app talks only to `https://app.hadir.chat`.
- Hadir Chat and «حاضر AI» read only what the key they use is allowed to read. «حاضر AI» has a read-only role.
- Installing adds two roles and changes no standard role's permissions.
- Saving in ERPNext never waits for Hadir Chat.
- Disconnect any time from Hadir Settings: every key the app made is revoked at once and its secret removed, even if Hadir Chat cannot be reached. Uninstalling does the same.
- Privacy policy: https://hadir.chat/en/legal/privacy

## Free app, Hadir Chat plan

- The app is free and open source (MIT).
- Hadir Chat is a subscription: plans are on https://hadir.chat/en/pricing, and new workspaces start with a free trial.
- WhatsApp template fees are charged by Meta and paid by the merchant.
- Hadir Chat is a Meta Tech Provider.

## FAQ

**Which versions are supported?** ERPNext 15 and 16, one branch each.

**Does it change my roles or permissions?** No. It adds «Hadir AI Read» and «Hadir Send WhatsApp» and leaves every standard role as it was.

**Can «حاضر AI» change my data?** No. Its role is read-only. Your agents decide what is sent.

**Can an employee see more than in ERPNext?** No. Each employee works with their own permissions, and only after turning the option on.

**Which number does the WhatsApp button use?** Always the customer's own number on the record, never one typed in the form.

**What happens if Hadir Chat is down?** ERPNext keeps working. Customers and updates are sent later and retried.

---

## كيف يستخدمه فريقك

عملاؤك يكتبون لك في واتساب وإنستغرام وماسنجر ودردشة موقعك. وفي حاضر شات يرد عليهم فريقك كله من صندوق وارد واحد، ويشوف بجانب كل محادثة أوامر بيع العميل وشحناته وفواتيره من ERPNext. فإذا سأل العميل «وين طلبي؟» تكون الإجابة قدامك. ويقدر «حاضر AI» يكتب الرد من الطلب والفاتورة الحقيقية، وموظفك يراجعه ويرسله.

ومن داخل ERPNext، زر **WhatsApp** على العميل وعرض السعر وأمر البيع وفاتورة المبيعات يرسل رسالة أو قالبًا معتمدًا إلى رقم العميل نفسه عبر حاضر شات.

## المزايا

- **صندوق واحد:** واتساب (واجهة Cloud API الرسمية) وإنستغرام وماسنجر والدردشة المباشرة، مع الإسناد والوسوم والملاحظات الخاصة والردود المحفوظة.
- **ERPNext بجانب كل محادثة:** أوامر البيع والشحنات والمخزون والمدفوعات والفواتير الخاصة بالعميل داخل المحادثة.
- **جهات الاتصال:** عملاء ERPNext الجدد والمعدّلون يصيرون جهات اتصال في حاضر شات (اختياري).
- **إجراءات من المحادثة:** إنشاء عروض الأسعار والعملاء المحتملين والتعليقات في ERPNext بصلاحيات الموظف نفسه.
- **«حاضر AI»:** يقرأ العملاء والأصناف والمخزون والطلبات والفواتير بدور للقراءة فقط، ويكتب الردود لفريقك.
- **الفريق:** كل موظف يعمل بصلاحياته في ERPNext، وفقط بعد ما يفعّل الخيار بنفسه.
- **الجوال:** تطبيق حاضر شات للآيفون (App Store) وجوالات هواوي (AppGallery).
- **العربية أولًا:** واجهة عربية كاملة من اليمين لليسار، والإنجليزية كذلك.

## ما يُزامن

- **عند الربط:** عنوان موقعك واسم الشركة وعملتها، ومفاتيح المستخدمَين التقنيين للتطبيق، وقائمة مستخدمي النظام (البريد والاسم الكامل وهل الحساب مفعّل ونوع المستخدم) ليطابقهم حاضر شات مع فريقك. وتتحدّث القائمة عند تغيّر المستخدمين.
- **العملاء (اختياري):** اسم العميل الجديد أو المعدّل وجواله وبريده، تُرسل بعد الحفظ ويُعاد إرسالها كل 15 دقيقة عند التعذّر.
- **إشعارات التغيير:** إشعارات قصيرة بأن عميلًا أو عرض سعر أو أمر بيع أو إشعار تسليم أو فاتورة مبيعات أو قيد دفع أو مستخدمًا تغيّر، فيقرأ حاضر شات آخر نسخة بمفتاحه.
- **فحص الحالة كل 15 دقيقة:** إصدارات Frappe وERPNext والتطبيق وقائمة التطبيقات المثبتة.

## البيانات والخصوصية

- لا يُرسل شيء قبل أن يربط مدير النظام الموقع عمدًا برمز من حاضر شات.
- التطبيق يتصل بـ `https://app.hadir.chat` فقط.
- حاضر شات و«حاضر AI» يقرآن فقط ما يسمح به المفتاح المستخدم، و«حاضر AI» له دور للقراءة فقط.
- التثبيت يضيف دورين ولا يغيّر صلاحيات أي دور قياسي.
- الحفظ في ERPNext لا ينتظر حاضر شات أبدًا.
- ألغِ الربط في أي وقت من Hadir Settings: تُلغى كل مفاتيح التطبيق فورًا ويُحذف سرّها حتى لو تعذّر الوصول إلى حاضر شات، وحذف التطبيق يفعل الشيء نفسه.
- سياسة الخصوصية: https://hadir.chat/ar/legal/%D8%A7%D9%84%D8%AE%D8%B5%D9%88%D8%B5%D9%8A%D8%A9

## تطبيق مجاني وباقة حاضر شات

- التطبيق مجاني ومفتوح المصدر (MIT).
- حاضر شات اشتراك: الباقات على https://hadir.chat/ar/pricing، وكل مساحة عمل جديدة تبدأ بتجربة مجانية.
- رسوم قوالب واتساب تحصّلها Meta ويدفعها التاجر.
- حاضر شات Meta Tech Provider.

## أسئلة شائعة

**أي إصدارات مدعومة؟** ERPNext 15 و16، ولكل إصدار فرعه.

**هل يغيّر أدواري أو صلاحياتي؟** لا، يضيف «Hadir AI Read» و«Hadir Send WhatsApp» ويترك كل دور قياسي كما هو.

**هل يقدر «حاضر AI» يغيّر بياناتي؟** لا، دوره للقراءة فقط، وموظفوك هم اللي يقررون وش ينرسل.

**هل يشوف الموظف أكثر من صلاحياته في ERPNext؟** لا، كل موظف يعمل بصلاحياته، وفقط بعد ما يفعّل الخيار.

**أي رقم يستخدمه زر واتساب؟** دائمًا رقم العميل المسجّل في السجل، وليس رقمًا يُكتب في النموذج.

**وش يصير إذا تعطّل حاضر شات؟** ERPNext يكمل شغله، وتُرسل البيانات لاحقًا ويُعاد المحاولة.
