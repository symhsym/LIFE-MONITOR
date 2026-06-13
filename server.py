from __future__ import annotations

import datetime as dt
import json
import mimetypes
import os
import secrets
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "demo_state.json"
DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"


def load_env_file() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()

DEFAULT_PORT = int(os.environ.get("PORT", "5173"))
DEEPSEEK_API_KEY = os.environ.get("DEEPSEEK_API_KEY", "").strip()
DEMO_ACCESS_CODE = os.environ.get("DEMO_ACCESS_CODE", "").strip()
DEMO_MODEL = os.environ.get("DEMO_MODEL", "deepseek-v4-pro").strip()
DEMO_DAILY_REQUEST_LIMIT = int(os.environ.get("DEMO_DAILY_REQUEST_LIMIT", "200"))
DEMO_MAX_USERS_PER_DAY = int(os.environ.get("DEMO_MAX_USERS_PER_DAY", "5"))
DEMO_MAX_AGE = int(os.environ.get("DEMO_MAX_AGE", "100"))
DEMO_MAX_TOKENS = int(os.environ.get("DEMO_MAX_TOKENS", "1600"))
DEMO_TEMPERATURE = float(os.environ.get("DEMO_TEMPERATURE", "0.6"))
DEMO_TOP_P = float(os.environ.get("DEMO_TOP_P", "0.85"))
DEMO_MODEL_RETRIES = int(os.environ.get("DEMO_MODEL_RETRIES", "2"))
DEMO_MAX_REQUEST_BYTES = int(os.environ.get("DEMO_MAX_REQUEST_BYTES", "120000"))
STATE_LOCK = threading.Lock()
STAT_KEYS = ("appearance", "intelligence", "family", "luck", "constitution", "happiness")
GENDER_VALUES = ("男", "女", "随机")
MAJOR_CHOICE_AGES = (6, 12, 15, 18, 22, 25, 28, 30, 35, 45, 55, 60, 70)

ARCHETYPE_RULES = [
    {
        "id": "fragile_genius_rise",
        "name": "病骨天才逆袭",
        "when": lambda s: s["constitution"] <= 2 and s["intelligence"] >= 8 and s["family"] <= 3,
        "note": "体弱、聪明、家贫，若撑过幼年，大病之后可能靠考试、技术或生意翻身。",
    },
    {
        "id": "beautiful_rebel",
        "name": "漂亮叛逆少年",
        "when": lambda s: s["appearance"] >= 8 and s["intelligence"] <= 3,
        "note": "颜值高但读书吃力，青春期早恋、逃课、危险社交概率显著升高。",
    },
    {
        "id": "bad_luck_streak",
        "name": "低运坎坷命",
        "when": lambda s: s["luck"] <= 2,
        "note": "低运气导致考试、求职、投资、出行和健康事件更容易遇到坏结果。",
    },
    {
        "id": "rich_underachiever",
        "name": "富家低智托底",
        "when": lambda s: s["family"] >= 8 and s["intelligence"] <= 3,
        "note": "家境提供托底资源，但也可能养成依赖、挥霍或被安排的人生。",
    },
    {
        "id": "poor_top_student",
        "name": "寒门学霸",
        "when": lambda s: s["family"] <= 2 and s["intelligence"] >= 8,
        "note": "教育改变命运概率提高，但压力、债务和照顾家庭会反复拖拽。",
    },
    {
        "id": "golden_child",
        "name": "顺风顺水型",
        "when": lambda s: s["family"] >= 7 and s["luck"] >= 7 and s["happiness"] >= 6,
        "note": "家庭、运气和心态都好，人生初期资源充足，但可能缺少抗压经验。",
    },
    {
        "id": "strong_body_low_family",
        "name": "苦力硬命",
        "when": lambda s: s["constitution"] >= 8 and s["family"] <= 3 and s["intelligence"] <= 5,
        "note": "体质强、家境差，容易早早承担体力劳动、外出打工或进厂。",
    },
    {
        "id": "low_happiness_shadow",
        "name": "阴郁底色",
        "when": lambda s: s["happiness"] <= 2,
        "note": "快乐低导致童年压抑、社交退缩、婚恋和职业选择更容易被消耗。",
    },
    {
        "id": "beauty_and_brain",
        "name": "高颜高智竞争者",
        "when": lambda s: s["appearance"] >= 8 and s["intelligence"] >= 8,
        "note": "颜值和智商双高，升学、社交和职业机会变多，也更容易被期待和嫉妒裹挟。",
    },
    {
        "id": "plain_scholar",
        "name": "寡淡书生",
        "when": lambda s: s["appearance"] <= 2 and s["intelligence"] >= 8,
        "note": "外貌弱、智商高，容易靠学习或技术前进，但青春期自卑和孤独感明显。",
    },
    {
        "id": "debt_family",
        "name": "债务家庭",
        "when": lambda s: s["family"] <= 2 and s["luck"] <= 3,
        "note": "低家境低运气，家庭债务、亲人疾病、打工补贴家用的概率显著提高。",
    },
    {
        "id": "healthy_but_unlucky",
        "name": "硬身体倒霉命",
        "when": lambda s: s["constitution"] >= 8 and s["luck"] <= 2,
        "note": "身体扛得住，但总在关键节点遇到事故、误判或错失机会。",
    },
    {
        "id": "social_butterfly",
        "name": "人缘桃花型",
        "when": lambda s: s["appearance"] >= 7 and s["happiness"] >= 7 and s["luck"] >= 5,
        "note": "外向有吸引力，朋友和恋爱机会多，也可能因人情关系改变轨迹。",
    },
    {
        "id": "isolated_poor_child",
        "name": "贫困孤独型",
        "when": lambda s: s["family"] <= 2 and s["happiness"] <= 2,
        "note": "家境差且快乐低，留守、被忽视、早早懂事和情感匮乏概率升高。",
    },
    {
        "id": "middle_stable",
        "name": "普通稳定型",
        "when": lambda s: all(3 <= s[key] <= 7 for key in STAT_KEYS),
        "note": "多数属性中等，人生更像普通人：升学、工作、婚育、房贷和父母养老逐步展开。",
    },
    {
        "id": "all_in_family",
        "name": "资源碾压型",
        "when": lambda s: s["family"] >= 10,
        "note": "家境极高，教育、住房和试错机会充足，但家庭控制、继承压力或阶层婚恋会出现。",
    },
    {
        "id": "all_in_luck",
        "name": "中彩票式好运",
        "when": lambda s: s["luck"] >= 10,
        "note": "好运极高，关键节点经常碰到贵人、补录、意外机会和风险躲避。",
    },
    {
        "id": "glass_body_charm",
        "name": "病弱漂亮型",
        "when": lambda s: s["constitution"] <= 2 and s["appearance"] >= 8,
        "note": "身体弱但外貌突出，容易被照顾、被注视，也容易陷入依附关系和健康危机。",
    },
    {
        "id": "hard_worker",
        "name": "笨拙勤苦型",
        "when": lambda s: s["intelligence"] <= 3 and s["constitution"] >= 7 and s["happiness"] >= 5,
        "note": "读书不占优，但吃苦能力强，适合技能、体力、服务业或小生意路径。",
    },
    {
        "id": "empty_shell_elite",
        "name": "高配空心型",
        "when": lambda s: s["family"] >= 7 and s["appearance"] >= 7 and s["happiness"] <= 2,
        "note": "外在条件好但内心低落，容易在人前体面、人后崩塌。",
    },
]

SKILL_FILES = [
    ("出生背景", ROOT / "skills" / "worldbuilding.md"),
    ("人生类型规则", ROOT / "skills" / "life_archetypes.md"),
    ("年度纪事", ROOT / "skills" / "yearly_chronicle.md"),
    ("事件选择", ROOT / "skills" / "event_choices.md"),
    ("现实人生色彩", ROOT / "skills" / "genre_palette.md"),
]


class DemoError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def today_key() -> str:
    return dt.date.today().isoformat()


def load_demo_state() -> dict[str, Any]:
    if not STATE_PATH.exists():
        return {"date": today_key(), "request_count": 0, "clients": []}

    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        state = {}

    if state.get("date") != today_key():
        return {"date": today_key(), "request_count": 0, "clients": []}

    state.setdefault("request_count", 0)
    state.setdefault("clients", [])
    return state


def save_demo_state(state: dict[str, Any]) -> None:
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def clamp_int(value: Any, minimum: int, maximum: int, fallback: int) -> int:
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        return fallback
    return max(minimum, min(maximum, number))


def normalize_stats(stats: Any, fallback: dict[str, int] | None = None) -> dict[str, int]:
    fallback = fallback or {key: 5 for key in STAT_KEYS}
    if not isinstance(stats, dict):
        stats = {}
    return {
        key: clamp_int(stats.get(key), 0, 10, fallback.get(key, 5))
        for key in STAT_KEYS
    }


def normalize_history(history: Any) -> list[dict[str, Any]]:
    if not isinstance(history, list):
        return []

    normalized: list[dict[str, Any]] = []
    for item in history[-100:]:
        if not isinstance(item, dict):
            continue
        age = clamp_int(item.get("age"), 0, DEMO_MAX_AGE, 0)
        normalized.append({
            "age": age,
            "title": str(item.get("title") or "")[:80],
            "chronicle": str(item.get("chronicle") or "")[:260],
            "summary": str(item.get("summary") or "")[:180],
            "selectedChoice": str(item.get("selectedChoice") or "")[:80],
            "stats": normalize_stats(item.get("stats")),
        })
    return normalized


def normalize_selected_choice(choice: Any) -> dict[str, str] | None:
    if not isinstance(choice, dict):
        return None
    choice_id = str(choice.get("id") or "")[:8]
    text = str(choice.get("text") or "")[:80].strip()
    if not text:
        return None
    return {"id": choice_id, "text": text}


def estimate_max_age(stats: dict[str, int]) -> int:
    constitution = stats.get("constitution", 5)
    luck = stats.get("luck", 5)
    family = stats.get("family", 5)
    if constitution >= 10:
        return DEMO_MAX_AGE
    raw = 1 + constitution * 8 + luck * 1.4 + family * 0.8
    return clamp_int(raw, 1, DEMO_MAX_AGE, 75)


def roll_percent(chance: int) -> bool:
    return secrets.randbelow(100) < chance


def random_age(minimum: int, maximum: int) -> int:
    if maximum <= minimum:
        return minimum
    return minimum + secrets.randbelow(maximum - minimum + 1)


def normalize_gender(value: Any) -> str:
    if value in {"男", "女"}:
        return str(value)
    if value == "随机":
        return "男" if secrets.randbelow(2) == 0 else "女"
    return "随机"


def next_checkpoint_after(age: int, scheduled: dict[str, Any], max_age: int) -> int | None:
    points = [point for point in MAJOR_CHOICE_AGES if point > age]
    points.extend(int(key) for key in scheduled.keys() if str(key).isdigit() and int(key) > age)
    points = [point for point in points if point <= max_age]
    return min(points) if points else None


def detect_archetypes(stats: dict[str, int]) -> list[dict[str, str]]:
    matches: list[dict[str, str]] = []
    for rule in ARCHETYPE_RULES:
        if rule["when"](stats):
            matches.append({"id": rule["id"], "name": rule["name"], "note": rule["note"]})
    return matches


def build_rule_state(stats: dict[str, int], gender: str) -> dict[str, Any]:
    archetypes = detect_archetypes(stats)
    tags = [item["id"] for item in archetypes]
    rule_state: dict[str, Any] = {
        "lifeId": secrets.token_hex(8),
        "gender": gender,
        "initialStats": stats,
        "archetypes": archetypes,
        "tags": tags,
        "scheduled": {},
        "flags": [],
        "resolvedAges": [],
        "lastChoiceAge": 0,
        "nextChoiceGap": 2 + secrets.randbelow(2),
    }

    max_age = estimate_max_age(stats)
    scheduled = rule_state["scheduled"]
    flags = rule_state["flags"]

    if stats["constitution"] == 0:
        if roll_percent(70):
            scheduled["1"] = {
                "kind": "infant_death",
                "fatal": True,
                "title": "未能满周岁",
                "detail": "体质为 0 触发硬概率：70% 出生后夭折。写成现实医疗和家庭处境，不要煽情过度。",
                "statDelta": {"happiness": -3, "constitution": -10},
            }
            max_age = 1
        else:
            flags.append("zero_constitution_survivor")
            scheduled["1"] = {
                "kind": "miracle_infant_survival",
                "fatal": False,
                "title": "从病危里活下来",
                "detail": "体质为 0 但躲过 70% 夭折概率。写一场幼年大病后的侥幸生还，并留下长期体弱。",
                "statDelta": {"constitution": 1, "luck": 1},
            }
            max_age = max(max_age, random_age(45, 78))
            if stats["intelligence"] >= 8 and stats["family"] <= 3:
                flags.append("illness_to_wealth")
                scheduled[str(random_age(24, 36))] = {
                    "kind": "illness_to_wealth",
                    "fatal": False,
                    "title": "病后翻身",
                    "detail": "幼年大病未死，智商高家境差，成年后靠技术、考试、创业或生意挣到一笔改变命运的钱。",
                    "statDelta": {"family": 3, "happiness": 2, "constitution": -1},
                }

    if stats["constitution"] == 1 and roll_percent(35):
        age = random_age(1, 5)
        scheduled[str(age)] = {
            "kind": "early_childhood_death",
            "fatal": True,
            "title": "幼年病逝",
            "detail": "体质 1 触发 35% 幼年严重疾病死亡概率，写成现实医疗条件下的无力。",
            "statDelta": {"constitution": -5, "happiness": -4},
        }
        max_age = min(max_age, age)

    if "beautiful_rebel" in tags:
        scheduled.setdefault("13", {
            "kind": "early_romance",
            "fatal": False,
            "title": "早恋和逃课",
            "detail": "颜值很高但智商低，初中阶段被同伴和异性关注牵着走，开始早恋、逃课、成绩下滑。不要写露骨性内容。",
            "statDelta": {"happiness": 1, "intelligence": -1, "luck": -1},
        })
        if stats["luck"] <= 3 and roll_percent(45):
            age = random_age(16, 20)
            scheduled[str(age)] = {
                "kind": "rebel_fatal_accident",
                "fatal": True,
                "title": "冲动后的事故",
                "detail": "颜高智低叛逆线叠加低运气，青春后期因危险社交、骑车、斗殴、酒局或夜归事故早逝。",
                "statDelta": {"luck": -3, "constitution": -10, "happiness": -5},
            }
            max_age = min(max_age, age)

    if "poor_top_student" in tags:
        scheduled.setdefault("18", {
            "kind": "gaokao_crossroads",
            "fatal": False,
            "title": "高考改变命运",
            "detail": "寒门学霸线：高考或升学成为关键节点，要写贫困、期待和现实压力。",
            "statDelta": {"intelligence": 1, "family": 1, "happiness": 1},
        })

    if "bad_luck_streak" in tags:
        for age in (7, 12, 18, 22, 30, 40):
            if roll_percent(45):
                scheduled.setdefault(str(age), {
                    "kind": "bad_luck_setback",
                    "fatal": False,
                    "title": "又差了一口气",
                    "detail": "低运气硬概率：关键年份出现差一点失败、名额错过、误诊、被骗、摔伤或工作失手。",
                    "statDelta": {"luck": -1, "happiness": -1},
                })

    if "debt_family" in tags:
        scheduled.setdefault(str(random_age(8, 16)), {
            "kind": "family_debt",
            "fatal": False,
            "title": "家里欠下钱",
            "detail": "低家境低运气触发家庭债务或亲人疾病，孩子过早意识到钱的重要。",
            "statDelta": {"family": -2, "happiness": -1},
        })

    if "golden_child" in tags or "all_in_family" in tags:
        scheduled.setdefault(str(random_age(18, 24)), {
            "kind": "resource_boost",
            "fatal": False,
            "title": "资源铺路",
            "detail": "家庭资源在升学、留学、买房、实习或创业上明显托举主角。",
            "statDelta": {"family": 1, "happiness": 1},
        })

    if "strong_body_low_family" in tags:
        scheduled.setdefault(str(random_age(16, 22)), {
            "kind": "early_labor",
            "fatal": False,
            "title": "早早扛事",
            "detail": "体质强家境差，较早进入工地、工厂、外卖、物流或体力劳动，为家里挣钱。",
            "statDelta": {"constitution": 1, "family": 1, "happiness": -1},
        })

    if "empty_shell_elite" in tags:
        scheduled.setdefault(str(random_age(20, 32)), {
            "kind": "elite_burnout",
            "fatal": False,
            "title": "体面下的空洞",
            "detail": "条件好但快乐低，人前体面，人后长期空心，在学业、婚恋或职场中爆发一次崩溃。",
            "statDelta": {"happiness": -2, "constitution": -1},
        })

    teen_death_chance = max(0, 12 - stats["constitution"] - stats["luck"])
    if max_age > 19 and teen_death_chance and roll_percent(teen_death_chance):
        age = random_age(13, 19)
        scheduled.setdefault(str(age), {
            "kind": "teen_random_death",
            "fatal": True,
            "title": "少年早逝",
            "detail": "随机寿命硬概率：体质或运气偏低时，十几岁可能因事故、急病、溺水、车祸或意外早逝。写得克制现实。",
            "statDelta": {"constitution": -10, "happiness": -5},
        })
        max_age = min(max_age, age)

    rule_state["maxAge"] = max(1, min(max_age, DEMO_MAX_AGE))
    return rule_state


def apply_stat_delta(stats: dict[str, int], delta: dict[str, Any] | None) -> dict[str, int]:
    updated = dict(stats)
    for key, value in (delta or {}).items():
        if key in updated:
            updated[key] = clamp_int(updated[key] + int(value), 0, 10, updated[key])
    return updated


def fallback_choices_for_age(age: int) -> list[dict[str, str]]:
    if age <= 6:
        return [
            {"id": "A", "text": "顺着父母安排"},
            {"id": "B", "text": "表现得更倔"},
        ]
    if age <= 18:
        return [
            {"id": "A", "text": "把学习放第一"},
            {"id": "B", "text": "跟朋友混得近"},
            {"id": "C", "text": "听家里安排"},
        ]
    if age <= 30:
        return [
            {"id": "A", "text": "去大城市闯"},
            {"id": "B", "text": "留在熟悉地方"},
            {"id": "C", "text": "先求稳定"},
        ]
    if age <= 55:
        return [
            {"id": "A", "text": "拼事业"},
            {"id": "B", "text": "顾家庭"},
            {"id": "C", "text": "换条路试试"},
        ]
    return [
        {"id": "A", "text": "保重身体"},
        {"id": "B", "text": "多陪家人"},
    ]


def build_health_directive(stats: dict[str, int], mode: str) -> str:
    constitution = stats["constitution"]
    if constitution >= 9:
        return (
            "体质为 9-10：出生时必须写成身体强壮、发育好、少病少灾。"
            "create_world 阶段严禁描写早产、先天病、出生病危、长期体弱或重大疾病。"
            "除非后端 forcedEvent 明确指定疾病或事故，普通年份也不要把疾病作为核心事件。"
        )
    if constitution >= 7:
        return "体质为 7-8：整体健康，偶有小病但恢复快；开局不要写严重疾病。"
    if constitution >= 4:
        return "体质为 4-6：普通体质，可以有常见小病，但不要把出生写成病危。"
    if constitution >= 2:
        return "体质为 2-3：偏弱，幼年容易生病，可写体弱、住院或家人担心。"
    if constitution == 1:
        return "体质为 1：极弱，后端可能触发幼年重病或死亡；如无 forcedEvent，也应保持病弱底色。"
    return "体质为 0：极端病弱，后端已按硬概率安排 1 岁夭折或侥幸生还分支。"


def build_rule_directive(payload: dict[str, Any]) -> dict[str, Any]:
    mode = payload.get("mode")
    stats = normalize_stats(payload.get("stats"))
    gender = normalize_gender(payload.get("gender"))
    if mode == "create_world":
        rule_state = build_rule_state(stats, gender)
        names = "、".join(item["name"] for item in rule_state["archetypes"]) or "普通人生"
        return {
            "ruleState": rule_state,
            "instructions": [
                "后端已根据六项状态绑定人生类型，模型不得自行改判类型。",
                build_health_directive(stats, mode),
                f"本局人生类型：{names}。这些类型只用于出生背景气质，不得剧透未来事件。",
                "开局只写出生背景，不写未来具体结局。",
            ],
            "forcedEvent": None,
        }

    rule_state = payload.get("ruleState") if isinstance(payload.get("ruleState"), dict) else {}
    current_age = int(payload.get("age") or 0)
    age = current_age + 1
    scheduled = rule_state.get("scheduled") if isinstance(rule_state.get("scheduled"), dict) else {}
    max_age = clamp_int(payload.get("maxAge"), 1, DEMO_MAX_AGE, rule_state.get("maxAge", DEMO_MAX_AGE))
    forced = scheduled.get(str(age))
    selected_choice = payload.get("selectedChoice") if isinstance(payload.get("selectedChoice"), dict) else None
    if not forced and age in MAJOR_CHOICE_AGES:
        forced = {
            "kind": "major_choice",
            "fatal": False,
            "requireChoice": True,
            "title": f"{age}岁的岔路",
            "detail": "重大年龄节点必须给玩家选择。结合年龄阶段写真实人生岔路，例如入学、中考、高考、工作、恋爱婚育、买房、父母养老、退休或健康管理。",
            "statDelta": {},
        }
    if not forced and selected_choice:
        choice_text = str(selected_choice.get("text") or "")[:80]
        forced = {
            "kind": "choice_consequence",
            "fatal": False,
            "requireChoice": False,
            "title": f"{age}岁：选择的后果",
            "detail": f"上一年玩家选择了“{choice_text}”。本年必须写出这个选择造成的具体后果，并把长期影响写入 summary；不要再给新选择，除非后端另有 requireChoice。",
            "statDelta": {},
        }
    if not forced and 1 <= age <= 5:
        if age == 3:
            forced = {
                "kind": "kindergarten_start",
                "fatal": False,
                "requireChoice": False,
                "title": "3岁：上幼儿园",
                "detail": "幼儿期硬规则：只写上幼儿园、托管或在家附近被照看的平实变化，不要增加疾病、事故、家庭巨变、天才表现或复杂戏剧。",
                "statDelta": {},
            }
        else:
            forced = {
                "kind": "early_childhood_quiet",
                "fatal": False,
                "targetAge": age,
                "title": f"{age}岁：无事发生",
                "detail": "1-5 岁幼儿期硬规则：除非后端已安排死亡或生死事件，否则这一年只写很短的平稳长大，不要增加额外戏剧。",
                "statDelta": {},
                "quietSpan": True,
            }
    if not forced:
        if roll_percent(50):
            forced = {
                "kind": "quiet_year",
                "fatal": False,
                "targetAge": age,
                "title": f"{age}岁：无事发生",
                "detail": "平淡年份：这一年没有重大事件，写“无事发生”或类似短句，再补一句学习、工作、家庭或身体状态如何平稳延续。",
                "statDelta": {},
                "quietSpan": True,
            }
        else:
            forced = roll_dynamic_event(stats, rule_state, age)
            if forced and not forced.get("fatal") and "requireChoice" not in forced:
                forced["requireChoice"] = roll_percent(50)
            if not forced:
                should_choose = roll_percent(50)
                forced = {
                    "kind": "routine_choice" if should_choose else "ordinary_event",
                    "fatal": False,
                    "requireChoice": should_choose,
                    "title": f"{age}岁的波澜",
                    "detail": (
                        "普通事件年份：结合当前年龄和 summary 写一个现实但不夸张的事件。"
                        "普通事件年份的选择出现由后端按 50% 概率控制。"
                        "如果 requireChoice 为 true，必须给玩家选择；否则只写一件小事的影响。"
                    ),
                    "statDelta": {},
                }
    if not forced:
        forced = {
            "kind": "quiet_year",
            "fatal": False,
            "targetAge": age,
            "title": f"{age}岁：无事发生",
            "detail": "兜底平淡年份：这一年没有重大事件。",
            "statDelta": {},
            "quietSpan": True,
        }

    instructions = [
        "后端规则层已经判断本年倾向，模型只负责按 forcedEvent 写故事，不得新增第二个核心事件。",
        build_health_directive(stats, mode),
        "如果 forcedEvent.requireChoice 为 true，本年必须 hasEvent=true 并给 2 到 4 个 choices。",
        "如果 forcedEvent.quietSpan 为 true，age 仍然只能等于上一轮 age + 1，并用很短篇幅写这一年无大事发生。",
        "如果 payload.history 不为空，必须维持历史连续性；如果 payload.selectedChoice 不为空，必须写出该选择的具体后果。",
        "1-5 岁不要加太多戏：除死亡或后端生死硬事件外，只写平稳成长；3 岁可写上幼儿园或托管。",
    ]
    if forced:
        instructions.append("forcedEvent 是硬规则事件，必须执行。")

    return {"ruleState": rule_state, "instructions": instructions, "forcedEvent": forced}


def prepare_model_payload(payload: dict[str, Any], rule_directive: dict[str, Any] | None = None) -> dict[str, Any]:
    rule_directive = rule_directive or build_rule_directive(payload)
    archetypes = rule_directive["ruleState"].get("archetypes", [])
    if payload.get("mode") == "create_world":
        archetypes = [{"id": item.get("id"), "name": item.get("name")} for item in archetypes]
    payload["ruleDirective"] = {
        "instructions": rule_directive["instructions"],
        "forcedEvent": rule_directive["forcedEvent"],
        "archetypes": archetypes,
        "flags": rule_directive["ruleState"].get("flags", []) if payload.get("mode") != "create_world" else [],
    }
    payload["ruleState"] = rule_directive["ruleState"]
    model_payload = dict(payload)
    model_payload["ruleState"] = {
        "lifeId": rule_directive["ruleState"].get("lifeId"),
        "archetypes": archetypes,
        "flags": payload["ruleDirective"]["flags"],
        "choiceHistory": rule_directive["ruleState"].get("choiceHistory", [])[-30:],
    }
    return model_payload


def should_use_model(payload: dict[str, Any], rule_directive: dict[str, Any]) -> bool:
    if payload.get("mode") == "create_world":
        return True
    if isinstance(payload.get("selectedChoice"), dict):
        return True
    forced = rule_directive.get("forcedEvent")
    if not forced:
        return True
    return not bool(forced.get("quietSpan"))


def build_local_quiet_result(payload: dict[str, Any], rule_directive: dict[str, Any]) -> dict[str, Any]:
    prepare_model_payload(payload, rule_directive)
    return fallback_model_result(payload)


def roll_dynamic_event(stats: dict[str, int], rule_state: dict[str, Any], age: int) -> dict[str, Any] | None:
    tags = set(rule_state.get("tags") or [])

    if stats["luck"] <= 1 and roll_percent(35):
        return {
            "kind": "bad_luck_minor",
            "fatal": False,
            "title": "不顺的一年",
            "detail": "低运气动态硬概率：这一年做什么都差一点，出现小病、丢钱、考试失常、被误会或工作失误之一。",
            "statDelta": {"happiness": -1, "luck": -1},
        }

    if stats["constitution"] <= 2 and age <= 12 and roll_percent(22):
        return {
            "kind": "childhood_illness",
            "fatal": roll_percent(8 if stats["constitution"] == 2 else 18),
            "title": "身体又出问题",
            "detail": "低体质动态硬概率：幼年出现一次明显疾病或住院风险。",
            "statDelta": {"constitution": -1, "happiness": -1},
        }

    if "beautiful_rebel" in tags and 14 <= age <= 18 and roll_percent(40):
        return {
            "kind": "rebel_year",
            "fatal": False,
            "title": "越走越野",
            "detail": "漂亮叛逆线动态事件：早恋、逃课、夜不归宿、和混乱朋友圈绑定，学业继续滑落。不要写露骨性内容。",
            "statDelta": {"intelligence": -1, "happiness": 1, "luck": -1},
        }

    if "all_in_luck" in tags and roll_percent(28):
        return {
            "kind": "lucky_break",
            "fatal": False,
            "title": "运气突然帮忙",
            "detail": "极高运气动态事件：补录、贵人、捡漏、躲过事故或赶上政策红利。",
            "statDelta": {"luck": 1, "happiness": 1},
        }

    if "low_happiness_shadow" in tags and roll_percent(24):
        return {
            "kind": "emotional_shadow",
            "fatal": False,
            "title": "心里暗了一块",
            "detail": "低快乐动态事件：孤独、压抑、家庭冷漠或关系破裂影响这一年。",
            "statDelta": {"happiness": -1, "constitution": -1},
        }

    return None


def validate_payload(payload: dict[str, Any]) -> None:
    mode = payload.get("mode")
    if mode not in {"create_world", "next_year"}:
        raise DemoError("未知的游戏模式。", 400)

    stats = normalize_stats(payload.get("stats"))
    payload["stats"] = stats
    payload["gender"] = normalize_gender(payload.get("gender"))
    payload["history"] = normalize_history(payload.get("history"))
    payload["selectedChoice"] = normalize_selected_choice(payload.get("selectedChoice"))


def validate_demo_access(headers: Any, payload: dict[str, Any]) -> None:
    if not DEEPSEEK_API_KEY:
        raise DemoError("服务器还没有配置 DEEPSEEK_API_KEY。请在 .env 或部署平台环境变量中设置。", 500)
    if not DEMO_ACCESS_CODE:
        raise DemoError("服务器还没有配置 DEMO_ACCESS_CODE。请先设置体验码。", 500)

    demo_code = headers.get("x-demo-code", "").strip()
    client_id = headers.get("x-client-id", "").strip()

    if not secrets.compare_digest(demo_code, DEMO_ACCESS_CODE):
        raise DemoError("体验码不正确。", 403)
    if not client_id or len(client_id) > 80:
        raise DemoError("缺少有效的客户端标识。请刷新页面后重试。", 400)

    if payload.get("mode") == "next_year":
        stats = normalize_stats(payload.get("stats"))
        max_age = clamp_int(payload.get("maxAge"), 1, DEMO_MAX_AGE, estimate_max_age(stats))
        if int(payload.get("age") or 0) >= min(max_age, DEMO_MAX_AGE):
            raise DemoError("这段人生已经走到终点。", 429)

    with STATE_LOCK:
        state = load_demo_state()
        clients = state["clients"]

        if client_id not in clients:
            if len(clients) >= DEMO_MAX_USERS_PER_DAY:
                raise DemoError(f"今日 Demo 名额已满，最多 {DEMO_MAX_USERS_PER_DAY} 人使用。", 429)
            clients.append(client_id)
            save_demo_state(state)


def reserve_model_request() -> None:
    with STATE_LOCK:
        state = load_demo_state()
        if state["request_count"] >= DEMO_DAILY_REQUEST_LIMIT:
            raise DemoError(f"今日 Demo 请求次数已达上限：{DEMO_DAILY_REQUEST_LIMIT} 次。", 429)

        state["request_count"] += 1
        save_demo_state(state)


def load_skills() -> str:
    docs: list[str] = []
    for title, path in SKILL_FILES:
        docs.append(f"# {title}\n{path.read_text(encoding='utf-8')}")
    return "\n\n---\n\n".join(docs)


def build_system_prompt(skills: str) -> str:
    return f"""
你是一个大模型驱动的真实中国式人生模拟器游戏引擎。你必须主要依赖临场生成，不要使用固定剧本。

你会收到两种 mode：

1. create_world：
   根据玩家初始设定和性别生成出生地、家庭背景、时代和出生画像。
   这一阶段就是 0 岁出生信息，要直接写出生于哪里、什么样的家庭、父母对出生的态度，或模拟出生那一刻的事件画像；不要写未来纪事，不要剧透未来结局。

2. next_year：
   根据后端 ruleDirective 推进人生。
   每次只能推进一岁，每一年都必须输出纪事。
   如果 ruleDirective.quietSpan 为 true，表示这一岁是平淡年份，要写“无事发生/平稳过去/没有大事”之类短纪事，不要跳过年龄。
   普通事件是否出现选择由后端 requireChoice 控制；重大年龄节点必须给选择。
   payload.history 是隐藏的过往年份记录，前端不会展示，但你必须用它保持人物、家庭、健康、教育、职业和关系的连续性。
   如果 payload.selectedChoice 不为空，它是玩家上一轮选择，本年必须写出具体后果，并把长期影响写入 summary。

必须只输出一个合法 json 对象：
- 只能输出 json 本体，不要输出 Markdown、代码块、解释文字、前后缀。
- json 必须能被 Python 的 json.loads 直接解析，不要使用中文引号，不要多余逗号，不要注释。
- 所有字段名必须使用下面模板里的英文 key，字段顺序也尽量照抄模板，缺字段会被视为错误。
- 字符串内部尽量不要使用英文双引号；如必须使用，必须正确转义。
- 布尔值必须使用 true/false，数字不能加引号，choices 必须是数组。
- 输出到最后一个 `}}` 后立刻停止，不要追加任何文字。

create_world 输出 JSON：
{{
  "age": 0,
  "gender": "男/女",
  "world": "出生地标签。北上广深杭、省会或知名大城市可以写具体城市；其他地点写成“某省小县城/小镇/农村/小城市”",
  "title": "0岁：出生",
  "worldDirection": "出生地、家庭结构、父母职业、父母对出生的态度、出生那一刻的事件画像，中文，120-220字，不要剧透未来",
  "summary": "压缩到120字以内的长期状态摘要，供下一轮继续",
  "maxAge": 数字,
  "stats": {{ "appearance": 0-10, "intelligence": 0-10, "family": 0-10, "luck": 0-10, "constitution": 0-10, "happiness": 0-10 }},
  "isAlive": true,
  "hasEvent": false,
  "choices": []
}}

next_year 输出 JSON：
{{
  "age": 数字,
  "gender": "男/女",
  "world": "出生地或当前长期生活地点标签",
  "title": "本年标题",
  "chronicle": "本年纪事，中文。普通年份 40-120 字，重大年份 160-320 字",
  "summary": "压缩到120字以内的长期状态摘要，供下一轮继续",
  "maxAge": 数字,
  "stats": {{ "appearance": 0-10, "intelligence": 0-10, "family": 0-10, "luck": 0-10, "constitution": 0-10, "happiness": 0-10 }},
  "isAlive": 布尔值,
  "lifeEndReason": "如果 isAlive 为 false，写明死亡或人生结束原因；否则为空字符串",
  "hasEvent": 布尔值,
  "choices": [
    {{ "id": "A", "text": "选项文本，20字以内" }},
    {{ "id": "B", "text": "选项文本，20字以内" }}
  ]
}}

规则：
- 不要特殊世界、穿越、玄幻、科幻、恐怖、悬疑或超自然设定；模拟真实中国式人生。
- 开局必须直接写 0 岁出生信息，不要写“未来将如何展开”这种概述。
- 出生地规则：北京、上海、广州、深圳、杭州、省会城市、明确知名大城市可以写具体城市名；其他地点不要写小众具体城市名，只写“某省小县城/某省小镇/某省农村/某省小城市”。
- 家境越低，越可能是农村、偏远县城、务农或打工家庭；家境越高，越可能是北上广深杭、省会、知名大城市、稳定职业、资源更好的家庭。
- 初始六种状态每项 0 到 10，不限制总点数。后续每年发生的事可能改变状态，stats 必须返回变化后的完整六项。
- 体质影响寿命和疾病风险。体质 10 可以活到 100 岁；体质 0 有可能 1 岁夭折，但不要机械决定，仍要结合运气、家境、医疗条件和事件。
- 每次 next_year 都必须返回一个年份纪事，age 必须等于上一轮 age + 1，不允许从 1 岁直接跳到 3 岁。
- 如果 ruleDirective.forcedEvent.quietSpan 为 true，只代表这一年平淡，写“无事发生/平稳过去/没有大事”之类短句，不要跳过多个年份。
- 每年最多一个核心事件，不要一年塞多个大事件。
- 1-5 岁不要有太多事件。除非 forcedEvent 是死亡或生死硬事件，否则只写平稳长大；3 岁可以写上幼儿园、托管或在家附近被照看，不要写疾病、事故、家庭巨变、早慧逆袭或复杂戏剧。
- 重大年龄节点必须出现选择：6、12、15、18、22、25、28、30、35、45、55、60、70 岁附近。
- 普通事件年份是否出现选择由后端 ruleDirective.forcedEvent.requireChoice 决定，概率约为 50%；不要自行额外增加 choices。
- 普通年份要短，简单带过成长、学习、工作、家庭气氛或健康变化。
- 重大年份才详细描述，例如爱情发生、高考、生大病、家人去世、影响一生的大事、换工作、生小孩、离婚、破产、升迁、搬家、重大事故等。
- 可选择事件不是每年都有。
- choices 只有 hasEvent 为 true 时才给 2 到 4 个；hasEvent 为 false 时 choices 为空数组。
- 年龄不得超过 {DEMO_MAX_AGE} 岁。
- 尊重玩家状态：颜值、智商、家境、运气、体质、快乐会影响处境和机会，但不要简单机械加减分。
- 用户 payload 会包含后端规则层生成的 ruleDirective。ruleDirective 是硬规则，不是创作建议。
- 如果 ruleDirective.forcedEvent 不为空，本年必须围绕该事件写，不得替换、弱化或新增第二个核心事件。
- ruleDirective.archetypes 是后端根据六项状态绑定的人生类型，模型不得自行改判类型。
- 如果 user 传入 selectedChoice，要让选择产生具体后果，且后果可以改变之后的人际关系、学历、职业、健康、家境或心态。
- 前端只展示当前年份，不展示历史；但 payload.history 会提供隐藏历史，summary 仍必须保留继续推进所需的关键记忆和未解决后果。

下面是可由开发者调整的 skills 文档，请优先遵守：
{skills or "暂无 skills 文档，按默认规则运行。"}
""".strip()


def build_deepseek_request_body(payload: dict[str, Any], stream: bool = False) -> dict[str, Any]:
    skills = load_skills()
    if "ruleDirective" not in payload or "ruleState" not in payload:
        model_payload = prepare_model_payload(payload)
    else:
        model_payload = dict(payload)
        model_payload["ruleState"] = {
            "lifeId": payload["ruleState"].get("lifeId"),
            "archetypes": payload["ruleDirective"].get("archetypes", []),
            "flags": payload["ruleDirective"].get("flags", []),
            "choiceHistory": payload["ruleState"].get("choiceHistory", [])[-30:],
        }

    request_body = {
        "model": DEMO_MODEL,
        "max_tokens": DEMO_MAX_TOKENS,
        "temperature": DEMO_TEMPERATURE,
        "top_p": DEMO_TOP_P,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": build_system_prompt(skills)},
            {"role": "user", "content": json.dumps(model_payload, ensure_ascii=False, indent=2)},
        ],
    }
    if stream:
        request_body["stream"] = True
    return request_body


def make_deepseek_request(request_body: dict[str, Any]) -> urllib.request.Request:
    return urllib.request.Request(
        DEEPSEEK_URL,
        data=json.dumps(request_body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
        },
        method="POST",
    )


def read_deepseek_content(request_body: dict[str, Any]) -> str:
    request = make_deepseek_request(request_body)

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise DemoError(f"DeepSeek 请求失败：{error.code} {detail[:300]}", 502) from error
    except urllib.error.URLError as error:
        raise DemoError(f"无法连接 DeepSeek：{error.reason}", 502) from error

    data = json.loads(raw)
    content = data.get("choices", [{}])[0].get("message", {}).get("content")
    if not content:
        raise DemoError("DeepSeek 没有返回故事内容。", 502)
    return content


def call_deepseek(payload: dict[str, Any]) -> dict[str, Any]:
    request_body = build_deepseek_request_body(payload)
    last_error: DemoError | None = None

    for attempt in range(max(1, DEMO_MODEL_RETRIES + 1)):
        try:
            content = read_deepseek_content(request_body)
            result = parse_model_json(content)
            return normalize_result(result, payload)
        except DemoError as error:
            last_error = error
            if attempt >= DEMO_MODEL_RETRIES:
                break

    return fallback_model_result(payload, str(last_error) if last_error else "")


def fallback_model_result(payload: dict[str, Any], reason: str = "") -> dict[str, Any]:
    mode = payload.get("mode")
    stats = normalize_stats(payload.get("stats"))
    rule_state = payload.get("ruleState") if isinstance(payload.get("ruleState"), dict) else {}
    rule_directive = payload.get("ruleDirective") if isinstance(payload.get("ruleDirective"), dict) else {}

    if mode == "create_world":
        family = stats.get("family", 0)
        world = "某省小城市" if family >= 5 else "某省小县城"
        if family <= 2:
            world = "某省农村"
        result = {
            "age": 0,
            "gender": rule_state.get("gender") or payload.get("gender") or "随机",
            "world": world,
            "title": "0岁：出生",
            "worldDirection": (
                f"你出生在{world}的一家县医院。走廊里灯光发白，父亲在门口等消息，"
                "母亲疲惫地听见你的第一声哭。家里条件普通，但这个孩子的到来仍让大人们沉默地松了一口气。"
            ),
            "summary": f"出生于{world}，普通家庭，父母压力不小但愿意抚养。",
            "maxAge": estimate_max_age(stats),
            "stats": stats,
            "isAlive": True,
            "lifeEndReason": "",
            "hasEvent": False,
            "choices": [],
        }
        return normalize_result(result, payload)

    current_age = int(payload.get("age") or 0)
    next_age = min(current_age + 1, DEMO_MAX_AGE)
    forced_event = rule_directive.get("forcedEvent") if isinstance(rule_directive.get("forcedEvent"), dict) else None
    title = f"{next_age}岁：无事发生"
    chronicle = "这一年无事发生，日子按部就班地过去。生活没有突然转向，只在身体、家庭和心情里留下很轻的痕迹。"
    has_event = False
    choices: list[dict[str, str]] = []
    if forced_event and not forced_event.get("quietSpan"):
        title = forced_event.get("title") or f"{next_age}岁的事件"
        chronicle = forced_event.get("detail") or "这一年发生了一件改变生活节奏的事。"
        has_event = bool(forced_event.get("requireChoice"))
        choices = fallback_choices_for_age(next_age) if has_event else []
    if forced_event and forced_event.get("fatal"):
        title = forced_event.get("title") or f"{next_age}岁：人生终点"
        chronicle = forced_event.get("detail") or "这一年，命运突然收束，这段人生走到了终点。"
        has_event = False
        choices = []

    result = {
        "age": next_age,
        "gender": payload.get("gender") or rule_state.get("gender") or "随机",
        "world": payload.get("world") or "中国某地",
        "worldDirection": payload.get("worldDirection") or "",
        "title": title,
        "chronicle": chronicle,
        "summary": payload.get("summary") or chronicle,
        "maxAge": payload.get("maxAge") or estimate_max_age(stats),
        "stats": stats,
        "isAlive": not bool(forced_event and forced_event.get("fatal")),
        "lifeEndReason": title if forced_event and forced_event.get("fatal") else "",
        "hasEvent": has_event,
        "choices": choices,
    }
    return normalize_result(result, payload)


def parse_model_json(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start:end + 1]

    try:
        result = json.loads(text)
    except json.JSONDecodeError as error:
        raise DemoError("DeepSeek 返回的不是合法 JSON。已强化格式要求；如果仍出现，请降低随机性。", 502) from error

    if not isinstance(result, dict):
        raise DemoError("DeepSeek 返回的 JSON 顶层不是对象。", 502)
    return result


def normalize_result(result: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    mode = payload.get("mode")
    payload_stats = normalize_stats(payload.get("stats"))
    rule_state = payload.get("ruleState") if isinstance(payload.get("ruleState"), dict) else {}
    rule_directive = payload.get("ruleDirective") if isinstance(payload.get("ruleDirective"), dict) else {}
    forced_event = rule_directive.get("forcedEvent") if isinstance(rule_directive.get("forcedEvent"), dict) else None
    if mode == "create_world":
        result["age"] = 0
        result["gender"] = rule_state.get("gender") or payload.get("gender") or "随机"
        result.setdefault("world", "中国某地")
        result.setdefault("title", "人生开始")
        result.setdefault("worldDirection", result.get("chronicle") or "这段人生将在真实的中国日常中展开。")
        result.setdefault("summary", result.get("worldDirection") or "")
        result["stats"] = payload_stats
        result["maxAge"] = clamp_int(rule_state.get("maxAge"), 1, DEMO_MAX_AGE, estimate_max_age(payload_stats))
        result["ruleState"] = rule_state
        result["isAlive"] = True
        result["lifeEndReason"] = ""
        result["hasEvent"] = False
        result["choices"] = []
        return result

    payload_max_age = clamp_int(payload.get("maxAge"), 1, DEMO_MAX_AGE, estimate_max_age(payload_stats))
    current_age = int(payload.get("age") or 0)
    fallback_age = min(current_age + 1, DEMO_MAX_AGE, payload_max_age)
    result["age"] = fallback_age
    result["gender"] = payload.get("gender") or rule_state.get("gender") or "随机"
    result.setdefault("world", payload.get("world") or "中国某地")
    result.setdefault("worldDirection", payload.get("worldDirection") or "")
    result.setdefault("title", "无题纪事")
    result.setdefault("chronicle", "这一年悄然过去，命运暂时没有留下清晰的文字。")
    result.setdefault("summary", payload.get("summary") or "")
    result["stats"] = normalize_stats(result.get("stats"), payload_stats)
    if forced_event:
        result["title"] = forced_event.get("title") or result["title"]
        result["stats"] = apply_stat_delta(payload_stats, forced_event.get("statDelta"))
        resolved_ages = rule_state.setdefault("resolvedAges", [])
        if result["age"] not in resolved_ages:
            resolved_ages.append(result["age"])
        if forced_event.get("fatal"):
            result["isAlive"] = False
            result["lifeEndReason"] = forced_event.get("title") or "这段人生已经走到终点。"
            result["maxAge"] = result["age"]
        elif not result.get("chronicle"):
            result["chronicle"] = forced_event.get("detail") or result["chronicle"]
        if forced_event.get("requireChoice"):
            result["hasEvent"] = True
            if not isinstance(result.get("choices"), list) or len(result.get("choices", [])) < 2:
                result["choices"] = fallback_choices_for_age(result["age"])
        if forced_event.get("quietSpan"):
            result["hasEvent"] = False
            result["choices"] = []
    result["maxAge"] = payload_max_age
    if forced_event and forced_event.get("fatal"):
        result["maxAge"] = result["age"]
        result["isAlive"] = False
    elif result["age"] >= payload_max_age:
        result["isAlive"] = False
        result.setdefault("lifeEndReason", "这段人生已经走到自然终点。")
    else:
        result["isAlive"] = True
        result["lifeEndReason"] = ""
    result["ruleState"] = rule_state
    result["hasEvent"] = bool(result.get("hasEvent"))
    selected_choice = payload.get("selectedChoice") if isinstance(payload.get("selectedChoice"), dict) else None
    if selected_choice:
        choice_history = rule_state.setdefault("choiceHistory", [])
        if isinstance(choice_history, list):
            choice_history.append({
                "fromAge": current_age,
                "resolvedAtAge": result["age"],
                "choice": str(selected_choice.get("text") or "")[:80],
                "resultTitle": str(result.get("title") or "")[:80],
                "resultSummary": str(result.get("summary") or "")[:180],
            })
            rule_state["choiceHistory"] = choice_history[-30:]
    if result["hasEvent"] and isinstance(result.get("choices"), list) and result["choices"]:
        rule_state["lastChoiceAge"] = result["age"]
        rule_state["nextChoiceGap"] = 2 + secrets.randbelow(2)
    if not result["isAlive"] and not result.get("lifeEndReason"):
        result["lifeEndReason"] = "这段人生已经走到终点。"
    if (
        not isinstance(result.get("choices"), list)
        or not result["hasEvent"]
        or not result["isAlive"]
        or result["age"] >= payload_max_age
        or result["age"] >= DEMO_MAX_AGE
    ):
        result["choices"] = []
        result["hasEvent"] = False
    return result


class LifeMonitorHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.serve_static()

    def do_POST(self) -> None:
        if self.path == "/api/game":
            self.handle_game()
            return
        self.send_json({"error": "Not found"}, status=404)

    def handle_game(self) -> None:
        try:
            request_data = self.read_json_body()
            payload = request_data.get("payload") or {}
            validate_payload(payload)
            validate_demo_access(self.headers, payload)
            rule_directive = build_rule_directive(payload)
            if should_use_model(payload, rule_directive):
                prepare_model_payload(payload, rule_directive)
                reserve_model_request()
                result = call_deepseek(payload)
            else:
                result = build_local_quiet_result(payload, rule_directive)
            self.send_json(result)
        except DemoError as error:
            self.send_json({"error": str(error)}, status=error.status)
        except Exception as error:
            self.send_json({"error": str(error)}, status=500)

    def serve_static(self) -> None:
        url_path = self.path.split("?", 1)[0]
        relative = "index.html" if url_path == "/" else url_path.lstrip("/")
        file_path = (ROOT / relative).resolve()

        if ROOT not in file_path.parents and file_path != ROOT:
            self.send_error(403)
            return

        if not file_path.is_file():
            self.send_error(404)
            return

        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if file_path.suffix in {".html", ".css", ".js", ".md"}:
            content_type += "; charset=utf-8"

        content = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def read_json_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length > DEMO_MAX_REQUEST_BYTES:
            raise DemoError(f"请求体过大，最大允许 {DEMO_MAX_REQUEST_BYTES} 字节。", 413)

        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw or "{}")

    def send_json(self, data: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write("%s - %s\n" % (self.address_string(), format % args))


def run_server() -> None:
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 6):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), LifeMonitorHandler)
        except OSError:
            continue
        print(f"Life simulator running at http://127.0.0.1:{port}")
        print(f"Demo limits: {DEMO_MAX_USERS_PER_DAY} users/day, {DEMO_DAILY_REQUEST_LIMIT} requests/day, age <= {DEMO_MAX_AGE}")
        server.serve_forever()
        return
    raise RuntimeError("没有可用端口，请检查 5173-5178 是否被占用。")


if __name__ == "__main__":
    run_server()
