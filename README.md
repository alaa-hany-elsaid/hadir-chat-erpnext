# Hadir Chat – Omnichannel Inbox & AI Sales for ERPNext

> حاضر شات: كل قنواتك في صندوق واحد، من واتساب وإنستغرام وماسنجر وتليجرام لمحادثة الموقع، ومعاها حاضر AI بيرد ويبيع ويحصّل من داخل ERPNext

A Frappe app (MIT) that connects ERPNext to [Hadir Chat](https://hadir.chat): your customers' WhatsApp, Instagram, Messenger and live-chat conversations in one inbox, with their ERPNext orders, invoices and contacts beside each conversation.

- **Supported versions:** ERPNext 15 and 16, one branch per version. This branch (`version-16`) is for **ERPNext 16**.

## Install

```bash
bench get-app https://github.com/alaa-hany-elsaid/hadir-chat-erpnext --branch version-16
bench --site your-site install-app hadir_erpnext
bench --site your-site migrate
```

Installing does not change any standard role's permissions.

## Connect

1. In Hadir Chat, open Settings → Integrations → ERPNext and copy the code.
2. In ERPNext, open **Hadir Settings**, paste the code and press **Connect**. Only a System Manager can connect.

That is all. Your customers, orders, invoices and team connect by themselves, and new and changed customers are sent to Hadir Chat. What your team may see or do from Hadir Chat is set in Hadir Chat.

To disconnect, open **Advanced → Disconnect** in Hadir Settings: everything the app made for Hadir Chat is removed at once, even if Hadir Chat cannot be reached. Uninstalling the app does the same.

## Hadir chat on your website

Hadir Settings has one switch: **Show Hadir chat on my website**. When it is on, your website visitors chat with your team in Hadir Chat, and the sales popup («إشعار المبيعات») shows with it when it is on in Hadir Chat. It is off until you turn it on, or until you press «تشغيل الموصى به» in Hadir Chat.

Signed-in website customers are recognised by Hadir Chat; nothing secret reaches the page. Under **Advanced** you can limit the chat to some pages, keep it off some pages, or hide it on phones. If you have several website channels in Hadir Chat, you choose one; with one, it is used by itself.

## Inside ERPNext

- **Hadir conversations** on the customer, quotation, sales order and sales invoice: the customer's conversations in Hadir Chat, both ways, and a reply or a private note from ERPNext.
- **WhatsApp** on the customer, quotation, sales order, sales invoice, delivery note, payment entry, lead and POS invoice: choose a channel and an approved template, and attach the document's PDF. Hadir Chat uses the customer's open conversation or opens one, and takes the phone from the document's own contact.
- **Link to accept** on an open quotation and **Payment link** on an unpaid sales invoice: a link made by Hadir Chat that works once and stops working if the document changes. Send it with the WhatsApp button.

## Security

- The app talks only to `https://app.hadir.chat`. A test address can be set only in `site_config.json` (`hadir_chat_engine_url`), and then it is really used.
- Connecting and disconnecting are POST only and for System Managers.
- Anyone who manages the ERPNext server can read and answer your Hadir Chat conversations through it; replies sent from ERPNext show in Hadir Chat as «عبر ERPNext» with the employee's name.
- Private addresses are never sent to Hadir Chat, and the app's logs never hold customer names, phones, emails or amounts.
- Saving in ERPNext never waits for Hadir Chat: customers and updates are sent after saving and retried.

## Support

[hadir.chat](https://hadir.chat) · License: MIT

---

# حاضر شات لـ ERPNext

تطبيق Frappe (رخصة MIT) يربط ERPNext بـ [حاضر شات](https://hadir.chat): محادثات عملائك في واتساب وإنستغرام وماسنجر والمحادثة المباشرة في صندوق واحد، ومعها طلباتهم وفواتيرهم وجهات اتصالهم في ERPNext بجانب كل محادثة.

- **الإصدارات المدعومة:** ERPNext 15 و16، لكل إصدار فرع. هذا الفرع (`version-16`) لـ **ERPNext 16**.

## التثبيت

```bash
bench get-app https://github.com/alaa-hany-elsaid/hadir-chat-erpnext --branch version-16
bench --site your-site install-app hadir_erpnext
bench --site your-site migrate
```

التثبيت لا يغيّر صلاحيات أي دور قياسي.

## الربط

1. في حاضر شات افتح الإعدادات ← التكاملات ← ERPNext وانسخ الرمز.
2. في ERPNext افتح **Hadir Settings**، والصق الرمز، واضغط **اربط**. الربط لمدير النظام فقط.

هذا كل شيء. يتصل عملاؤك وطلباتك وفواتيرك وفريقك تلقائيًا، ويُرسَل العملاء الجدد والمعدَّلون إلى حاضر شات. وما يستطيع فريقك رؤيته أو فعله من حاضر شات يُضبط في حاضر شات.

للفصل افتح **متقدم ← افصل** في Hadir Settings: يُحذف كل ما أنشأه التطبيق لحاضر شات فورًا، حتى لو تعذّر الوصول إلى حاضر شات. وإزالة التطبيق تفعل الشيء نفسه.

## محادثة حاضر في موقعك

في Hadir Settings مفتاح واحد: **أظهر محادثة حاضر في موقعي**. عند تشغيله يتحدث زوار موقعك مع فريقك في حاضر شات، ويظهر معها «إشعار المبيعات» إذا كان مفعّلًا في حاضر شات. يبقى متوقفًا حتى تشغّله، أو حتى تضغط «تشغيل الموصى به» في حاضر شات.

يتعرّف حاضر شات على عملاء الموقع المسجّلين دون أن يصل أي سر إلى الصفحة. ومن **متقدم** تستطيع حصر المحادثة في صفحات معينة، أو إخفاءها من صفحات، أو إخفاءها على الجوال. وإذا كان لديك أكثر من قناة موقع في حاضر شات تختار واحدة؛ ومع قناة واحدة تُستخدم تلقائيًا.

## داخل ERPNext

- **محادثات حاضر** على العميل وعرض السعر وأمر البيع وفاتورة المبيعات: محادثات العميل في حاضر شات في الاتجاهين، والرد أو ملاحظة خاصة من ERPNext.
- **واتساب** على العميل وعرض السعر وأمر البيع وفاتورة المبيعات وإشعار التسليم وقيد الدفع والعميل المحتمل وفاتورة نقطة البيع: اختر قناة وقالبًا معتمدًا، وأرفق ملف المستند. يستخدم حاضر شات محادثة العميل المفتوحة أو يفتح واحدة، ويأخذ الرقم من جهة اتصال المستند نفسها.
- **رابط القبول** على عرض سعر مفتوح و**رابط الدفع** على فاتورة غير مدفوعة: رابط يُنشئه حاضر شات يعمل مرة واحدة ويتوقف إذا تغيّر المستند. أرسله بزر واتساب.

## الأمان

- يتصل التطبيق بـ `https://app.hadir.chat` فقط. ويُضبط عنوان الاختبار في `site_config.json` فقط (`hadir_chat_engine_url`)، وعندها يُستخدم فعلًا.
- الربط والفصل بطلبات POST فقط ولمدير النظام.
- من يدير خادم ERPNext يستطيع قراءة محادثاتك في حاضر شات والرد عليها من خلاله، وتظهر الردود المرسلة من ERPNext في حاضر شات بعبارة «عبر ERPNext» مع اسم الموظف.
- لا تُرسل العناوين الخاصة إلى حاضر شات أبدًا، ولا تحتوي سجلات التطبيق على أسماء العملاء أو أرقامهم أو بريدهم أو المبالغ.
- الحفظ في ERPNext لا ينتظر حاضر شات: يُرسَل العملاء والتحديثات بعد الحفظ مع إعادة المحاولة.

## الدعم

[hadir.chat](https://hadir.chat) · الرخصة: MIT
