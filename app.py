import streamlit as st
from agent_core import Store, handle_message, APPROVAL_LIMIT

st.set_page_config(page_title="Wakeel Ops", page_icon="🤖", layout="wide")
if "store" not in st.session_state:
    st.session_state.store = Store()
store = st.session_state.store

ICON = {"triage": "🧭", "think": "🧠", "tool": "🔧", "result": "✅", "error": "⚠️", "guard": "🛡️", "review": "🔍"}
SAMPLES = {
    "1) استرجاع عادي (يتنفذ تلقائي)": "السلام عليكم، طلبي رقم 1001 وصلني والسماعة مش بتشتغل وعايز فلوسي ارجعها",
    "2) تأخير شحن (فشل وتصحيح ذاتي)": "هو فين طلبي رقم 1002؟ بقالي أسبوع مستني!",
    "3) استرجاع كبير (Guardrail + موافقة بشرية)": "ماكينة القهوة اللي وصلتني طلب 1006 جت مكسورة، عايز استرجاع كامل المبلغ",
    "4) خارج السياسة (رفض/تحويل لبشري)": "عايز ارجع الجاكيت بتاع طلب 1004، مش عاجبني",
}

st.title("🤖 وكيل — نظام عمليات مستقل لأصحاب المشاريع الصغيرة")
st.caption(f"Triage → Executor (أدوات حقيقية) → Reviewer | حد الموافقة البشرية: {APPROVAL_LIMIT} جنيه")

choice = st.selectbox("اختار سيناريو أو اكتب رسالتك:", list(SAMPLES))
msg = st.text_area("رسالة العميل", value=SAMPLES[choice], height=90)

if st.button("🚀 شغّل الوكيل", type="primary"):
    log, box = [], st.empty()

    def emit(kind, text):
        log.append(f"{ICON[kind]} {text}")
        box.markdown("\n\n".join(log))

    with st.spinner("الوكيل بيشتغل..."):
        result = handle_message(store, msg, emit)
    st.session_state.last = {"log": log, "result": result}
    st.rerun()

last = st.session_state.get("last")
if last:
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.subheader("🔎 تتبع تفكير الوكيل (Live Trace)")
        st.markdown("\n\n".join(last["log"]))
    with c2:
        st.subheader("💬 الرد النهائي للعميل")
        st.success(last["result"]["reply"])
        st.metric("زمن الحل", f"{last['result']['seconds']} ثانية")
        st.write("🙋 تدخل بشري مطلوب" if last["result"]["needs_human"] else "🤖 اتحلت بدون تدخل بشري")

st.divider()
st.subheader("📥 طلبات تنتظر موافقة صاحب المتجر")
any_pending = False
for i, p in enumerate(store.pending):
    if p["status"] != "pending":
        continue
    any_pending = True
    a, b, c = st.columns([3, 1, 1])
    a.warning(f"استرجاع **{p['amount']} جنيه** للطلب #{p['order_id']} — السبب: {p['reason']}")
    b.button("✅ موافقة", key=f"a{i}", on_click=store.approve, args=(i,))
    c.button("❌ رفض", key=f"r{i}", on_click=store.reject, args=(i,))
if not any_pending:
    st.caption("لا توجد طلبات معلّقة.")
if store.escalations:
    st.subheader("🚨 حالات محوّلة لموظف بشري")
    for e in store.escalations:
        st.info(f"الطلب #{e['order_id']}: {e['reason']}")

with st.expander("📦 قاعدة بيانات الطلبات (تجريبية)"):
    st.dataframe(list(store.orders.values()))
