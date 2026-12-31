import json
import community_store as cs
from store import need, stamp


def local_seeds():
    """Chỉ đọc tên và giọng mẫu tại chính máy này khi tạo hồ sơ."""
    from pathlib import Path

    p = Path(__file__).resolve().parents[1] / "agent_seeds.local.json"
    return json.loads(p.read_text("utf-8-sig")) if p.is_file() else {}


def path(l):
    return cs.root() / "agents" / cs.safe_id(l["channel"]) / "persona.json"


def load(l):
    p = path(l)
    need(p.is_file(), "Chưa có Agent cho " + l["alias"])
    v = json.loads(p.read_text("utf-8-sig"))
    need(
        v["channel"] == l["channel"] and v["revision"] >= 1,
        "Agent sai kênh hoặc phiên bản",
    )
    return v


def update(l, fields, create=False):
    p = path(l)
    need(
        create != p.exists(),
        "Agent đã tồn tại, dùng agent-update" if create else "Dùng agent-create trước",
    )
    if create:
        name, voice, post, reply = local_seeds().get(
            l["channel"],
            (
                l["name"],
                "Thân thiện, rõ ràng.",
                "Bạn muốn xem chủ đề nào tiếp theo?",
                "Cảm ơn bạn đã xem!",
            ),
        )
        v = dict(
            channel=l["channel"],
            name=name,
            voice=voice,
            topic=l.get("topic") or l["name"],
            address="Gọi người xem là bạn, xưng tên Agent",
            emoji="Tối đa một emoji nếu phù hợp",
            avoid="Không hứa hẹn, không bịa dữ kiện, không tranh cãi",
            memory="",
            post_example=post,
            reply_example=reply,
            revision=0,
        )
    else:
        v = load(l)
    need(create or fields, "Cần có trường muốn cập nhật")
    for key, value in fields.items():
        need(key in FIELDS, "Trường Agent không hợp lệ")
        v[key] = cs.text(value, 60 if key == "name" else 1200)
    v.update(revision=v["revision"] + 1, updated=stamp())
    with cs.db() as c:
        cs.atomic(p, json.dumps(v, indent=2, ensure_ascii=False) + "\n")
        cs.log(
            c,
            l["channel"],
            "agent",
            l["alias"],
            "CREATED" if create else "UPDATED",
            str(v["revision"]),
        )
    return v


FIELDS = (
    "name",
    "voice",
    "topic",
    "address",
    "emoji",
    "avoid",
    "memory",
    "post_example",
    "reply_example",
)


def setup(sub):
    for name in ("agent-create", "agent-update", "agent-show", "agent-list"):
        p = sub.add_parser(name)
        if name != "agent-list":
            p.add_argument("--alias", required=True)
        if name in ("agent-create", "agent-update"):
            for k in FIELDS:
                p.add_argument("--" + k.replace("_", "-"))


def dispatch(a):
    if a.cmd == "agent-list":
        return [
            dict(alias=l["alias"], agent=load(l) if path(l).exists() else None)
            for l in cs.linked()
        ]
    l = cs.linked(a.alias)
    if a.cmd == "agent-show":
        return load(l)
    return update(
        l,
        {k: getattr(a, k) for k in FIELDS if getattr(a, k) is not None},
        a.cmd == "agent-create",
    )
