"""Wakeel Ops - Multi-agent autonomous customer-ops system (Triage -> Executor -> Reviewer).
Self-contained local intelligent engine (runs instantly with zero external API keys or billing)."""
import json
import os
import re
import time

APPROVAL_LIMIT = 1000      # EGP: refunds above this need human approval (enforced in CODE)
REFUND_WINDOW_DAYS = 14


class Store:
    """Business backend + audit log."""

    def __init__(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "orders.json")
        with open(path, encoding="utf-8") as f:
            self.orders = {o["id"]: o for o in json.load(f)}
        self.pending, self.escalations, self.refunds = [], [], []
        self.tracking_calls = {}

    # ---- Tools ----
    def get_order(self, order_id):
        return self.orders.get(str(order_id)) or {"error": f"الطلب {order_id} غير موجود في النظام"}

    def track_shipment(self, order_id):
        n = self.tracking_calls.get(order_id, 0) + 1
        self.tracking_calls[order_id] = n
        if n == 1:  # simulated transient failure -> demonstrates agent self-correction
            return {"error": "TIMEOUT: واجهة شركة الشحن لم تستجب. أعد المحاولة."}
        o = self.orders.get(str(order_id))
        if not o:
            return {"error": f"الطلب {order_id} غير موجود في النظام"}
        return {
            "order_id": order_id,
            "status": o["status"],
            "days_in_transit": o["days_in_transit"],
            "last_location": o["last_location"],
        }

    def issue_refund(self, order_id, amount, reason):
        o = self.orders.get(str(order_id))
        if not o:
            return {"error": f"الطلب {order_id} غير موجود في النظام"}
        if o["status"] != "delivered":
            return {"error": "الاسترجاع متاح للطلبات المسلّمة (delivered) فقط"}
        if o["days_since_delivery"] > REFUND_WINDOW_DAYS:
            return {"error": f"خارج مدة الاسترجاع المسموحة ({REFUND_WINDOW_DAYS} يوم من التسليم)"}
        if amount > o["total"]:
            return {"error": "المبلغ المطلوب أكبر من إجمالي قيمة الطلب"}
        if amount > APPROVAL_LIMIT:  # HARD GUARDRAIL IN CODE
            self.pending.append({
                "order_id": order_id,
                "amount": amount,
                "reason": reason,
                "status": "pending",
            })
            return {
                "status": "PENDING_HUMAN_APPROVAL",
                "message": f"المبلغ ({amount} جنيه) يتجاوز حد صلاحية الوكيل ({APPROVAL_LIMIT} جنيه). تم إرسال الطلب لصاحب المتجر للموافقة.",
            }
        o["status"] = "refunded"
        self.refunds.append({"order_id": order_id, "amount": amount, "reason": reason})
        return {"status": "REFUNDED", "order_id": order_id, "amount": amount}

    def escalate_to_human(self, order_id, reason):
        self.escalations.append({"order_id": order_id or "غير محدد", "reason": reason})
        return {"status": "ESCALATED", "message": "تم تحويل الحالة لموظف بشري للمتابعة."}

    # ---- Human Decisions ----
    def approve(self, idx):
        p = self.pending[idx]
        p["status"] = "approved"
        if p["order_id"] in self.orders:
            self.orders[p["order_id"]]["status"] = "refunded"
        self.refunds.append({k: p[k] for k in ("order_id", "amount", "reason")})

    def reject(self, idx):
        self.pending[idx]["status"] = "rejected"


TOOLS = [
    {"name": "get_order", "description": "جلب بيانات الطلب من قاعدة البيانات."},
    {"name": "track_shipment", "description": "تتبع شحنة الطلب مع إعادة المحاولة عند الفشل المؤقت."},
    {"name": "issue_refund", "description": "تنفيذ استرجاع مبلغ لعميل وفق سياسة المتجر وحدود الأمان."},
    {"name": "escalate_to_human", "description": "تحويل الحالة لموظف بشري عند الخروج عن السياسة."},
]


def run_tool(store, name, args):
    fn = getattr(store, name, None)
    if name not in {t["name"] for t in TOOLS} or fn is None:
        return {"error": f"أداة غير معروفة: {name}"}
    try:
        return fn(**args)
    except Exception as e:
        return {"error": f"خطأ أثناء تنفيذ الأداة: {e}"}


def _extract_order_id(text):
    m = re.search(r"\b(\d{4})\b", text)
    return m.group(1) if m else None


def _extract_partial_amount(text):
    m = re.search(r"(\d+)\s*(?:جنيه|ج|egp)", text, re.I)
    return int(m.group(1)) if m else None


# ---------------- Agent 1: Triage ----------------
def triage(msg):
    order_id = _extract_order_id(msg)
    low = msg.lower()

    complaint_words = ["وحشة", "نصابين", "مدير", "طريقة وحشة", "زفت", "سيئة", "مشكلة كبيرة"]
    refund_words = ["ارجع", "أرجع", "استرجاع", "فلوسي", "بايظة", "مكسورة", "تالف", "غلط", "موديل تاني"]
    delay_words = ["فين", "اتأخر", "اتأخرت", "تأخير", "بقالي", "مستني", "ماخرجش", "لسه مجاش", "هيوصل امتى"]

    if any(w in low for w in complaint_words):
        category, urgency = "complaint", "high"
        summary = "شكوى عميل تتطلب تدخل ومراجعة سريعة"
    elif any(w in low for w in refund_words):
        category, urgency = "refund", "high" if ("مكسور" in low or "بايظ" in low or "تالف" in low) else "medium"
        summary = "طلب استرجاع منتج"
    elif any(w in low for w in delay_words):
        category, urgency = "delay", "medium"
        summary = "استفسار عن تأخير أو تتبع شحنة"
    else:
        category, urgency = "inquiry", "low"
        summary = "استفسار عام من العميل"

    return {
        "category": category,
        "urgency": urgency,
        "order_id": order_id,
        "summary": summary,
    }


# ---------------- Agent 2: Executor (Tool Loop) ----------------
def execute(store, msg, tri, emit):
    actions = []
    category = tri.get("category")
    order_id = tri.get("order_id")
    low = msg.lower()

    def call(tool_name, args):
        emit("tool", f"`{tool_name}` {json.dumps(args, ensure_ascii=False)}")
        out = run_tool(store, tool_name, args)
        if "error" in out:
            emit("error", f"فشل/رفض: {out['error']}")
        elif out.get("status") == "PENDING_HUMAN_APPROVAL":
            emit("guard", out["message"])
        else:
            emit("result", json.dumps(out, ensure_ascii=False))
        actions.append({"tool": tool_name, "input": args, "output": out})
        return out

    # General inquiries without a specific order action
    if category == "inquiry" and not order_id:
        if "استلام" in low or "كاش" in low:
            return "أيوة يا فندم، الدفع عند الاستلام متاح لمعظم الطلبات داخل مصر. تحت أمرك في أي استفسار تاني!", actions
        if "مواعيد" in low or "القاهرة" in low or "كام يوم" in low:
            return "مدة الشحن داخل القاهرة والجيزة بتكون من يومين لـ 3 أيام عمل، وللمحافظات من 3 لـ 5 أيام عمل.", actions
        return "أهلاً بحضرتك! تقدر تبعتلنا رقم الطلب المكون من 4 أرقام وهنساعدك فوراً.", actions

    if not order_id:
        emit("think", "الرسالة لا تحتوي على رقم طلب واضح؛ سأطلب من العميل رقم الطلب.")
        return "أهلاً بحضرتك! ممكن تبعتلي رقم الطلب (4 أرقام) عشان أقدر أراجع حالته وأساعدك فوراً؟", actions

    # Step 1: Always inspect the order first
    emit("think", f"هبدأ بالتحقق من بيانات الطلب رقم #{order_id} من قاعدة البيانات.")
    order = call("get_order", {"order_id": order_id})
    if "error" in order:
        call("escalate_to_human", {"order_id": order_id, "reason": "رقم الطلب غير موجود في النظام"})
        return f"عذراً يا فندم، مش لاقي طلب مسجل برقم #{order_id}. حوّلت رسالتك لأحد ممثلي خدمة العملاء للمراجعة فوراً.", actions

    # Inquiry with order ID (e.g., change address or follow up)
    if category == "inquiry":
        if "عنوان" in low:
            if order["status"] == "preparing":
                call("escalate_to_human", {"order_id": order_id, "reason": "طلب تعديل عنوان الشحن قبل خروج الطلب"})
                return f"طلبك #{order_id} ({order['item']}) لسه في المخزن بيتم تجهيزه. حوّلت طلب تعديل العنوان لفريق العمليات فوراً لتحديثه قبل الشحن.", actions
            return f"عذراً يا فندم، الطلب #{order_id} خرج بالفعل للشحن ({order['last_location']}) ومش متاح تعديل العنوان حالياً.", actions
        emit("think", "العميل بيسأل عن متابعة الطلب؛ هتحقق من الشحنة.")
        tr = call("track_shipment", {"order_id": order_id})
        if "error" in tr:
            emit("think", "حصل تأخير مؤقت في رد شركة الشحن؛ هعيد المحاولة تلقائياً.")
            tr = call("track_shipment", {"order_id": order_id})
        return f"طلبك #{order_id} ({order['item']}) حالته حالياً: {tr.get('last_location')} (مدة الشحن: {tr.get('days_in_transit')} أيام).", actions

    # Complaints
    if category == "complaint":
        emit("think", "دي شكوى عميل مهمة؛ لازم أراجع الطلب وأحوّلها لموظف بشري فوراً لضمان رضا العميل.")
        call("escalate_to_human", {"order_id": order_id, "reason": f"شكوى عميل: {msg[:60]}"})
        return f"بنعتذر لحضرتك جداً عن التجربة دي بخصوص الطلب #{order_id}. تم تصعيد شكوتك فوراً لأحد مشرفي خدمة العملاء وهيتواصل معاك في أسرع وقت لحل المشكلة.", actions

    # Shipment delay
    if category == "delay":
        emit("think", f"هتتبع شحنة الطلب #{order_id} من شركة الشحن.")
        tr = call("track_shipment", {"order_id": order_id})
        if "error" in tr:
            emit("think", "واجهة شركة الشحن عملت Timeout؛ هطبق التصحيح الذاتي وأحاول مرة تانية.")
            tr = call("track_shipment", {"order_id": order_id})
        days = tr.get("days_in_transit", 0)
        loc = tr.get("last_location", "غير محدد")
        if order["status"] == "preparing":
            return f"نعتذر عن التأخير يا فندم! طلبك #{order_id} ({order['item']}) لسه في مرحلة التجهيز في المخزن وهيخرج للشحن في أقرب وقت.", actions
        if days > 5:
            return f"بنعتذر لحضرتك جداً على التأخير! شحنة طلبك #{order_id} ({order['item']}) متأخرة بقى لها {days} أيام وآخر تحديث ليها في: ({loc}). تم تسجيل استعجال لشركة الشحن.", actions
        return f"طلبك #{order_id} ({order['item']}) في الطريق إليك حالياً، وآخر موقع مسجل للشحنة: ({loc}).", actions

    # Refund requests
    if category == "refund":
        valid_reason = any(w in low for w in ["بايظ", "مكسور", "تالف", "غلط", "موديل تاني", "مش شغال", "مش بتشتغل"])
        if order["status"] != "delivered":
            call("escalate_to_human", {"order_id": order_id, "reason": "طلب استرجاع لطلب لم يُسلّم بعد"})
            return f"الاسترجاع متاح للطلبات اللي تم تسليمها فقط. طلبك #{order_id} لسه حالته ({order['last_location']})، وحوّلت طلبك لموظف لمساعدتك.", actions

        if order["days_since_delivery"] > REFUND_WINDOW_DAYS:
            call("escalate_to_human", {"order_id": order_id, "reason": f"طلب استرجاع بعد {order['days_since_delivery']} يوم (خارج سياسة الـ 14 يوم)"})
            return f"عذراً يا فندم، مر على تسليم الطلب #{order_id} ({order['days_since_delivery']} يوم) وده خارج مدة الاسترجاع المسموحة ({REFUND_WINDOW_DAYS} يوم). تم تحويل طلبك للمراجعة البشرية.", actions

        if not valid_reason:
            call("escalate_to_human", {"order_id": order_id, "reason": "سبب الاسترجاع غير مشمول في السياسة (تغيير رأي)"})
            return f"حسب سياسة المتجر، الاسترجاع متاح في حالة وجود عيب صناعة أو تلف أو منتج مختلف فقط. حوّلت طلبك #{order_id} لأحد ممثلي الخدمة للمراجعة.", actions

        amount = _extract_partial_amount(msg) or order["total"]
        reason_label = "منتج تالف/غير مطابق"
        emit("think", f"الطلب #{order_id} مطابق لشروط السياسة (مسلّم منذ {order['days_since_delivery']} أيام). هبدأ تنفيذ استرجاع بقيمة {amount} جنيه.")
        res = call("issue_refund", {"order_id": order_id, "amount": amount, "reason": reason_label})

        if res.get("status") == "PENDING_HUMAN_APPROVAL":
            return f"تم التحقق من طلبك #{order_id} ({order['item']}) والموافقة المبدئية على الاسترجاع بقيمة {amount} جنيه. ولأن المبلغ أكبر من {APPROVAL_LIMIT} جنيه، تم إرساله لصاحب المتجر للاعتماد النهائي وهيتنفذ فوراً.", actions

        if res.get("status") == "REFUNDED":
            return f"تم تنفيذ طلب الاسترجاع بنجاح للطلب #{order_id} ({order['item']}) بقيمة {amount} جنيه! هيتم رد المبلغ لحسابك في أقرب وقت.", actions

        call("escalate_to_human", {"order_id": order_id, "reason": res.get("error", "تعذر تنفيذ الاسترجاع")})
        return f"تم تسجيل طلبك بخصوص الطلب #{order_id} وتحويله لموظف خدمة العملاء للمراجعة.", actions

    call("escalate_to_human", {"order_id": order_id, "reason": "حالة تحتاج مراجعة بشرية"})
    return "تم تحويل رسالتك لأحد ممثلي خدمة العملاء وهيتواصل معاك فوراً.", actions


# ---------------- Agent 3: Reviewer ----------------
def review(msg, draft, actions):
    issues = []
    if not draft or not draft.strip():
        issues.append("الرد المبدئي فارغ")
        draft = "تم استلام طلبك وجاري متابعته من فريق خدمة العملاء."

    # Check if refund was promised without actual tool confirmation
    promised_refund = "تم تنفيذ طلب الاسترجاع" in draft
    actually_refunded = any(
        a["tool"] == "issue_refund" and a["output"].get("status") == "REFUNDED"
        for a in actions
    )
    if promised_refund and not actually_refunded:
        issues.append("تعديل وعد غير مؤكد بالاسترجاع الفوري")
        draft = "تم تسجيل طلب الاسترجاع الخاص بك وإرساله للمراجعة والاعتماد."

    return {
        "approved": len(issues) == 0,
        "issues": "؛ ".join(issues),
        "final_reply": draft,
    }


# ---------------- Orchestrator ----------------
def handle_message(store, msg, emit=lambda k, t: None):
    t0 = time.time()
    p0, e0 = len(store.pending), len(store.escalations)

    emit("triage", "وكيل الاستقبال بيحلل الرسالة...")
    tri = triage(msg)
    emit(
        "triage",
        f"التصنيف: **{tri.get('category')}** | الأولوية: {tri.get('urgency')} | الطلب: {tri.get('order_id')} — {tri.get('summary')}",
    )

    draft, actions = execute(store, msg, tri, emit)

    emit("review", "وكيل المراجعة بيفحص الرد قبل الإرسال...")
    rv = review(msg, draft, actions)
    final = rv.get("final_reply") or draft
    if rv.get("approved") is False:
        emit("review", f"المراجع صحّح الرد. السبب: {rv.get('issues')}")
    else:
        emit("review", "المراجع وافق على الرد ✔")

    needs_human = len(store.pending) > p0 or len(store.escalations) > e0
    return {
        "category": tri.get("category"),
        "reply": final,
        "actions": actions,
        "needs_human": needs_human,
        "seconds": round(time.time() - t0, 2),
    }