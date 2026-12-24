"""HamadAgent question handling.

First version: clear Arabic rules choose the tool and columns.
A language model replaces the rules in the next phase, while the
tools and the reviewer stay exactly as they are.
"""

from app import llm
from app.tools import group_sum, monthly_sum, numeric_summary, profile, top_groups

VALUE_WORDS = {
    "revenue": ["إيراد", "ايراد", "مبيعات", "دخل", "فلوس", "ربح", "revenue"],
    "units": ["وحدات", "كمية", "عدد", "units"],
    "Quantity": ["كمية", "وحدات", "عدد", "quantity"],
    "UnitPrice": ["سعر", "أسعار", "اسعار", "unitprice"],
}
GROUP_WORDS = {
    "city": ["مدينة", "مدينه", "منطقة", "city"],
    "product": ["منتج", "product"],
    "date": ["تاريخ", "يوم", "date"],
    "Country": ["دولة", "دول", "بلد", "بلدان", "country"],
    "Description": ["منتج", "منتجات", "سلعة", "وصف", "description"],
}


def _find_column(question: str, mapping: dict, available: list[str]) -> str | None:
    lowered_question = question.lower()
    for column, words in mapping.items():
        if column in available and any(
            word.lower() in lowered_question for word in words
        ):
            return column
    lowered = question.lower()
    for column in available:
        if column.lower() in lowered:
            return column
    return None


def answer(rows: list[dict], question: str) -> dict:
    """Answer one Arabic question with a tool result and its source."""
    info = profile(rows)
    # A question with no known column word goes to the language model.
    known = _find_column(question, VALUE_WORDS, info["numeric_columns"])
    if known is None:
        choice = llm.plan(question, info["columns"], info["numeric_columns"])
        if choice:
            value_column = choice["value_column"]
            group_column = choice.get("group_column")
            if choice["tool"] in ("group_sum", "top_groups", "compare") and group_column:
                result = (
                    top_groups(rows, group_column, value_column, 10)
                    if choice["tool"] == "top_groups"
                    else group_sum(rows, group_column, value_column)
                )
                top = result["groups"][0] if result["groups"] else None
                return {
                    "answer": (
                        f"أعلى {group_column} هي {top['name']} بمجموع {top['total']:,.0f} "
                        f"من عمود {value_column}."
                        if top else "ما لقيت بيانات كافية للجواب."
                    ),
                    "confidence": 85,
                    "source": f"النموذج اللغوي اختار أداة التجميع على عمودي {value_column} و{group_column} من {info['rows']} صف، والرقم من الأداة",
                    "chart": result["groups"],
                    "recommendation": (
                        f"{top['name']} في الصدارة، فحافظ على قوتها وراقب أقرب منافس لها."
                        if top else ""
                    ),
                }
            result = numeric_summary(rows, value_column)
            operation = choice.get("operation", "sum")
            labels = {"sum": "مجموع", "average": "متوسط", "max": "أعلى قيمة في", "min": "أقل قيمة في"}
            return {
                "answer": f"{labels.get(operation, 'مجموع')} {value_column} هو {result.get(operation, result['sum']):,.0f}.",
                "confidence": 85,
                "source": f"النموذج اللغوي اختار أداة الملخص الرقمي على عمود {value_column} من {result['count']} قيمة، والرقم من الأداة",
                "chart": [],
            }
    value_column = known
    group_column = _find_column(
        question, GROUP_WORDS,
        [c for c in info["columns"] if c != value_column],
    )

    if value_column and any(w in question for w in ("شهري", "شهر", "زمني")):
        date_column = next(
            (c for c in info["columns"] if "date" in c.lower() or "تاريخ" in c),
            None,
        )
        if date_column:
            result = monthly_sum(rows, date_column, value_column)
            top = max(result["groups"], key=lambda g: g["total"], default=None)
            return {
                "answer": (
                    f"أعلى شهر هو {top['name']} بمجموع {top['total']:,.0f} "
                    f"من عمود {value_column}."
                    if top else "ما لقيت تواريخ كافية للتحليل الزمني."
                ),
                "confidence": 90,
                "source": f"أداة التجميع الشهري على عمودي {value_column} و{date_column}",
                "chart": result["groups"],
                "recommendation": "راقب الأشهر الأعلى وكرر أسباب نجاحها، وانتبه للأشهر المنخفضة.",
            }

    if value_column and any(w in question for w in ("أفضل", "افضل", "توب", "top")):
        group_column = _find_column(
            question, GROUP_WORDS,
            [c for c in info["columns"] if c not in info["numeric_columns"]],
        ) or next(
            (c for c in info["columns"] if c not in info["numeric_columns"]),
            None,
        )
        if group_column:
            result = top_groups(rows, group_column, value_column, 10)
            top = result["groups"][0] if result["groups"] else None
            return {
                "answer": (
                    f"الأفضل هو {top['name']} بمجموع {top['total']:,.0f} "
                    f"من عمود {value_column}، وهذي أفضل {len(result['groups'])}."
                    if top else "ما لقيت بيانات كافية."
                ),
                "confidence": 90,
                "source": f"أداة أفضل ١٠ على عمودي {value_column} و{group_column}",
                "chart": result["groups"],
                "recommendation": "ركز على الأوائل لأنهم يقودون النتيجة، وحاول ترفع اللي بعدهم.",
            }

    if value_column and "قارن" in question:
        cities = sorted({str(row["city"]).strip() for row in rows if "city" in row})
        names = [name for name in cities if name.lower() in question.lower()]
        if len(names) < 2 and "أول مدينتين" in question:
            result = group_sum(rows, "city", value_column)
            names = [g["name"] for g in result["groups"][:2]]
        if len(names) >= 2 and "city" in info["columns"]:
            result = group_sum(rows, "city", value_column)
            picked = [g for g in result["groups"] if g["name"] in names[:2]]
            if len(picked) == 2:
                diff = abs(picked[0]["total"] - picked[1]["total"])
                return {
                    "answer": (
                        f"{picked[0]['name']} مجموعها {picked[0]['total']:,.0f}، "
                        f"و{picked[1]['name']} مجموعها {picked[1]['total']:,.0f}، "
                        f"والفرق {diff:,.0f} لصالح {picked[0]['name']}."
                    ),
                    "confidence": 90,
                    "source": f"أداة التجميع على عمودي {value_column} وcity من {info['rows']} صف",
                    "chart": picked,
                }

    if value_column and group_column:
        result = group_sum(rows, group_column, value_column)
        top = result["groups"][0] if result["groups"] else None
        text = (
            f"أعلى {group_column} هي {top['name']} بمجموع {top['total']:,.0f} "
            f"من عمود {value_column}."
            if top else "ما لقيت بيانات كافية للجواب."
        )
        return {
            "answer": text,
            "confidence": 90,
            "source": f"أداة التجميع على عمودي {value_column} و{group_column} من {info['rows']} صف",
            "chart": result["groups"],
            "recommendation": (
                f"{top['name']} في الصدارة، فحافظ على قوتها وراقب أقرب منافس لها."
                if top else ""
            ),
        }

    if value_column:
        result = numeric_summary(rows, value_column)
        if any(word in question for word in ("أعلى", "اعلى", "أكبر", "اكبر", "أكثر", "اكثر", "الأول", "الاول")):
            text = f"أعلى قيمة في {value_column} هي {result['max']:,.0f}."
        elif any(word in question for word in ("أقل", "اقل", "أصغر", "اصغر", "الأخير", "الاخير")):
            text = f"أقل قيمة في {value_column} هي {result['min']:,.0f}."
        elif any(word in question for word in ("متوسط", "معدل")):
            text = f"متوسط {value_column} هو {result['average']:,.0f}."
        else:
            text = (
                f"مجموع {value_column} هو {result['sum']:,.0f}، "
                f"والمتوسط {result['average']:,.0f}."
            )
        return {
            "answer": text,
            "confidence": 90,
            "source": f"أداة الملخص الرقمي على عمود {value_column} من {result['count']} قيمة",
            "chart": [],
        }

    choice = llm.plan(question, info["columns"], info["numeric_columns"])
    if choice:
        value_column = choice["value_column"]
        group_column = choice.get("group_column")
        if choice["tool"] in ("group_sum", "top_groups", "compare") and group_column:
            result = (
                top_groups(rows, group_column, value_column, 10)
                if choice["tool"] == "top_groups"
                else group_sum(rows, group_column, value_column)
            )
            top = result["groups"][0] if result["groups"] else None
            return {
                "answer": (
                    f"أعلى {group_column} هي {top['name']} بمجموع {top['total']:,.0f} "
                    f"من عمود {value_column}."
                    if top else "ما لقيت بيانات كافية للجواب."
                ),
                "confidence": 85,
                "source": f"النموذج اللغوي اختار أداة التجميع على عمودي {value_column} و{group_column} من {info['rows']} صف، والرقم من الأداة",
                "chart": result["groups"],
                "recommendation": (
                    f"{top['name']} في الصدارة، فحافظ على قوتها وراقب أقرب منافس لها."
                    if top else ""
                ),
            }
        result = numeric_summary(rows, value_column)
        operation = choice.get("operation", "sum")
        labels = {"sum": "مجموع", "average": "متوسط", "max": "أعلى قيمة في", "min": "أقل قيمة في"}
        return {
            "answer": f"{labels.get(operation, 'مجموع')} {value_column} هو {result.get(operation, result['sum']):,.0f}.",
            "confidence": 85,
            "source": f"النموذج اللغوي اختار أداة الملخص الرقمي على عمود {value_column} من {result['count']} قيمة، والرقم من الأداة",
            "chart": [],
        }

    return {
        "answer": "ما فهمت السؤال على أعمدة هذا الملف. جرّب تسأل عن الإيرادات أو الوحدات حسب المدينة أو المنتج.",
        "confidence": 30,
        "source": "لم يتم اختيار أداة لأن السؤال لم يطابق عمودًا معروفًا",
        "chart": [],
    }
