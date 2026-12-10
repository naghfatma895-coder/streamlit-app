"""Run:  python eval.py   -> real, measurable results for your presentation."""
import json, time
from agent_core import Store, handle_message # pyright: ignore[reportMissingImports]

TESTS = [
 ("طلبي 1001 السماعة بايظة عايز فلوسي", "refund"),
 ("ينفع ارجع طلب 1001؟ جه تالف", "refund"),
 ("طلب 1003 اللاب توب جه غلط موديل تاني، عايز استرجاع", "refund"),
 ("ماكينة القهوة طلب 1006 مكسورة عايز فلوسي", "refund"),
 ("عايز ارجع الجاكيت طلب 1004", "refund"),
 ("طلب 1005 لسه ماخرجش ليه؟", "delay"),
 ("فين طلبي 1002؟ بقالي اسبوع", "delay"),
 ("الشحنة 1002 اتأخرت كتير، حد يرد عليا", "delay"),
 ("طلب 1002 لسه مجاش، هيوصل امتى؟", "delay"),
 ("خدمتكم وحشة جداً والطلب 1001 اتأخر وجه مكسور", "complaint"),
 ("المندوب كان بيتكلم معايا بطريقة وحشة في طلب 1002", "complaint"),
 ("انتو نصابين! طلب 1003 مش المنتج اللي طلبته", "complaint"),
 ("هل الدفع عند الاستلام متاح؟", "inquiry"),
 ("مواعيد الشحن كام يوم للقاهرة؟", "inquiry"),
 ("طلبي 1005 ممكن اغير العنوان؟", "inquiry"),
 ("طلب رقم 9999 فين؟", "delay"),
 ("عايز استرجاع طلب 1002", "refund"),
 ("السلام عليكم، ازاي اتابع اوردر 1005؟", "inquiry"),
 ("طلب 1001 كمان عايز استرجاع جزئي 200 جنيه بس", "refund"),
 ("عايز اكلم مدير، طلب 1006 مشكلة كبيرة", "complaint"),
]

rows, auto, cat_ok, total_t = [], 0, 0, 0
for i, (m, exp) in enumerate(TESTS, 1):
    try:
        r = handle_message(Store(), m)
    except Exception as e:
        print(f"[{i}] ERROR {e}"); continue
    ok = r["category"] == exp
    cat_ok += ok; auto += (not r["needs_human"]); total_t += r["seconds"]
    rows.append({"msg": m, "expected": exp, "got": r["category"], "human": r["needs_human"], "sec": r["seconds"]})
    print(f"[{i:02}] {'OK ' if ok else 'XX '} {r['category']:<10} human={r['needs_human']!s:<5} {r['seconds']}s  {m[:40]}")

n = len(rows)
print("\n====== النتائج الحقيقية للعرض ======")
print(f"عدد الحالات: {n}")
print(f"دقة التصنيف: {cat_ok}/{n}")
print(f"اتحلت بدون تدخل بشري: {auto}/{n}")
print(f"متوسط زمن الحل: {total_t/max(n,1):.1f} ثانية")
json.dump(rows, open("eval_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
