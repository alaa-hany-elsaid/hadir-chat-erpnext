# Hadir Chat for ERPNext

A Frappe app (MIT) that connects ERPNext to [Hadir Chat](https://hadir.chat): your customers' WhatsApp, Instagram, Messenger and live-chat conversations in one inbox, with their ERPNext orders, invoices and contacts beside each conversation.

- **Supported versions:** ERPNext 15 and 16, one branch per version. This branch (`version-15`) is for **ERPNext 15**.

## Install

```bash
bench get-app https://github.com/alaa-hany-elsaid/hadir-chat-erpnext --branch version-15
bench --site your-site install-app hadir_erpnext
bench --site your-site migrate
```

Installing adds the «Hadir AI Read» and «Hadir Send WhatsApp» roles. It does not change any standard role's permissions.

## Connect

1. In Hadir Chat, open Settings → Integrations → ERPNext and copy the pairing code (`HEP-…`).
2. In ERPNext, open **Hadir Settings**, paste the code and press **Pair**. Only a System Manager can pair.
3. Each employee who wants to work from Hadir Chat with their own ERPNext access turns on «Use Hadir Chat with my ERPNext access» on their own user.

To disconnect, press **Disconnect** in Hadir Settings: every key the app made is revoked at once, even if Hadir Chat cannot be reached. Uninstalling the app does the same.

## What it does

- Sends new and changed customers to Hadir Chat (optional), and shows each conversation's sales orders, deliveries and invoices to your team.
- Lets your team, and «حاضر AI» when you allow it, read customers, items, stock, orders and invoices through your own ERPNext permissions, and create quotations, leads and comments.
- A **WhatsApp** button on customers, quotations, sales orders and invoices sends a message or an approved template through Hadir Chat (needs the «Hadir Send WhatsApp» role).

## Security

- The app talks only to `https://app.hadir.chat`. A test address can be set only in `site_config.json` (`hadir_chat_engine_url`).
- Pairing, disconnecting and linking employees are POST only and for System Managers.
- No employee gets a key unless they turn on the option themselves; a key another tool uses is never replaced; revoking removes the secret from Frappe's own password store.
- Saving in ERPNext never waits for Hadir Chat: customers and updates are sent after saving and retried.

## Support

[hadir.chat](https://hadir.chat) · License: MIT

---

<div dir="rtl">

# حاضر شات لـ ERPNext

تطبيق Frappe (رخصة MIT) يربط ERPNext بـ [حاضر شات](https://hadir.chat): محادثات عملائك في واتساب وإنستغرام وماسنجر والدردشة المباشرة في صندوق وارد واحد، ومعها طلباتهم وفواتيرهم وجهات اتصالهم من ERPNext بجانب كل محادثة.

- **الإصدارات المدعومة:** ERPNext 15 و16، فرع لكل إصدار. هذا الفرع (`version-15`) لـ **ERPNext 15**.

## التثبيت

```bash
bench get-app https://github.com/alaa-hany-elsaid/hadir-chat-erpnext --branch version-15
bench --site your-site install-app hadir_erpnext
bench --site your-site migrate
```

يضيف التثبيت دوري «Hadir AI Read» و«Hadir Send WhatsApp»، ولا يغيّر صلاحيات أي دور قياسي.

## الربط

1. في حاضر شات افتح الإعدادات ← التكاملات ← ERPNext وانسخ رمز الربط (`HEP-…`).
2. في ERPNext افتح **Hadir Settings** والصق الرمز واضغط **Pair**. الربط لمدير النظام فقط.
3. كل موظف يريد العمل من حاضر شات بصلاحياته في ERPNext يفعّل «Use Hadir Chat with my ERPNext access» على مستخدمه.

لإلغاء الربط اضغط **Disconnect** في Hadir Settings: تُلغى فورًا كل المفاتيح التي أنشأها التطبيق حتى لو تعذّر الوصول إلى حاضر شات. وحذف التطبيق يفعل الشيء نفسه.

## ماذا يفعل

- يرسل العملاء الجدد والمعدّلين إلى حاضر شات (اختياري)، ويعرض لفريقك أوامر البيع والشحنات والفواتير في كل محادثة.
- يتيح لفريقك، ولـ «حاضر AI» إن سمحت، قراءة العملاء والأصناف والمخزون والطلبات والفواتير بصلاحياتك في ERPNext، وإنشاء عروض الأسعار والعملاء المحتملين والتعليقات.
- زر **WhatsApp** على العملاء وعروض الأسعار وأوامر البيع والفواتير يرسل رسالة أو قالبًا معتمدًا عبر حاضر شات (يحتاج دور «Hadir Send WhatsApp»).

## الأمان

- يتصل التطبيق بـ `https://app.hadir.chat` فقط، ولا يُضبط عنوان تجريبي إلا في `site_config.json` (`hadir_chat_engine_url`).
- الربط وإلغاؤه وربط الموظفين بطلبات POST فقط ولمدير النظام.
- لا يحصل موظف على مفتاح إلا إذا فعّل الخيار بنفسه، ولا يُستبدل مفتاح تستخدمه أداة أخرى، والإلغاء يحذف السر من مخزن كلمات المرور في Frappe نفسه.
- الحفظ في ERPNext لا ينتظر حاضر شات أبدًا: تُرسل البيانات بعد الحفظ ويُعاد المحاولة.

## الدعم

[hadir.chat](https://hadir.chat) · الرخصة: MIT

</div>
