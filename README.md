# وكيل (Wakeel Ops) — نظام عمليات مستقل متعدد الوكلاء

## التشغيل (10 دقايق)
1. نزّلوا Python 3.10+ من python.org (علّموا Add to PATH).
2. اعملوا حساب على console.anthropic.com وهاتوا API key وحطوا رصيد بسيط (5$ تكفي).
3. افتحوا Terminal جوه فولدر المشروع:

```
pip install -r requirements.txt
```

4. حطوا المفتاح:
   - Windows PowerShell: `$env:ANTHROPIC_API_KEY="sk-ant-..."`
   - Mac/Linux: `export ANTHROPIC_API_KEY="sk-ant-..."`
5. شغّلوا الواجهة: `streamlit run app.py`
6. شغّلوا الاختبار (للأرقام الحقيقية): `python eval.py`

## لو حصل خطأ
- اسم الموديل مش شغال؟ غيّروه: `$env:CLAUDE_MODEL="claude-sonnet-5-5"` أو أي موديل متاح على حسابكم.
- انسخوا رسالة الخطأ كاملة وادّوها لـ Claude وقولوله "صلّح".

## المعمارية
رسالة العميل → **وكيل الاستقبال** (تصنيف) → **وكيل التنفيذ** (حلقة أدوات: get_order / track_shipment / issue_refund / escalate_to_human) → **وكيل المراجعة** (فحص الأمان والجودة) → رد للعميل.
الـ Guardrail (حد 1000 جنيه) متطبق في **الكود** مش في البرومبت، يعني الوكيل مايقدرش يتخطاه.
