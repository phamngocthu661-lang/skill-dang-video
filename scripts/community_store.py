"""Independent community data. Never write to the video database."""

import contextlib, hashlib, json, os, re, sqlite3, tempfile, unicodedata
import store as st
from store import need, stamp


def root():
    return st.DATA / "community"


def encode(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def norm(x):
    return " ".join(unicodedata.normalize("NFC", x).split()).casefold()


def digest(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()


def atomic(path, s):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as t:
        t.write(s)
    os.replace(t.name, path)


def linked(alias=None):
    with contextlib.closing(
        sqlite3.connect(
            (st.DATA / "state.db").as_uri() + "?mode=ro", uri=True, timeout=4
        )
    ) as c:
        c.row_factory = sqlite3.Row
        rows = [
            dict(r)
            for r in c.execute(
                """select l.*,coalesce(i.topic,'') topic from links l left join channel_info i using(channel) where l.active=1 order by l.alias"""
            )
            if alias is None or r["alias"] == alias
        ]
    for r in rows:
        need(
            re.fullmatch(r"UC[\w-]{22}", r["channel"], re.ASCII), "ID kênh không hợp lệ"
        )
    if alias is not None:
        need(len(rows) == 1, "Mã kênh không hoạt động hoặc không duy nhất")
        return rows[0]
    return rows


def safe_id(value):
    need(
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value)
        and not re.fullmatch(r"(?i)CON|PRN|AUX|NUL|(?:COM|LPT)[0-9]", value),
        "Mã không hợp lệ",
    )
    return value


def text(x, n=1000):
    need(
        isinstance(x, str)
        and 0 < len(x.strip()) <= n
        and not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", x.replace("\r\n", "\n")),
        "Nội dung trống, quá dài hoặc có ký tự điều khiển",
    )
    return unicodedata.normalize("NFC", x.strip().replace("\r\n", "\n"))


SCHEMA = """
CREATE TABLE IF NOT EXISTS comments(
 id integer primary key, channel text, vid text, cid text, body text,
 category text, action text, reply text, state text, detail text, context text,
 updated text, unique(channel,vid,cid));
CREATE INDEX IF NOT EXISTS comment_state ON comments(channel,state);

CREATE TABLE IF NOT EXISTS posts(
 channel text, batch text, id text, body text, image text, image_sha text,
 at text, fingerprint text, state text, detail text default '', remote text default '',
 updated text, primary key(channel,id), unique(channel,fingerprint),unique(channel,at));
CREATE UNIQUE INDEX IF NOT EXISTS post_remote ON posts(channel,remote) WHERE remote<>'';

CREATE TABLE IF NOT EXISTS log(id integer primary key, at text, channel text, kind text, ref text, state text, detail text);
"""


@contextlib.contextmanager
def db(readonly=False):
    path = root() / "community.db"
    if not readonly:
        path.parent.mkdir(exist_ok=True, parents=True)
    with contextlib.closing(
        sqlite3.connect(
            path.as_uri() + ("?mode=ro" if readonly else "?mode=rwc"),
            uri=True,
            timeout=6,
            isolation_level=None,
        )
    ) as c:
        c.row_factory = sqlite3.Row
        if not readonly:
            c.executescript(SCHEMA)
        yield c


@contextlib.contextmanager
def transaction(c):
    c.execute("BEGIN IMMEDIATE")
    try:
        yield
        c.commit()
    except BaseException:
        c.rollback()
        raise


def log(c, cid, kind, ref, state, detail=""):
    c.execute(
        "insert into log(at,channel,kind,ref,state,detail) values(?,?,?,?,?,?)",
        (stamp(), cid, kind, ref, state, str(detail)[:350]),
    )
