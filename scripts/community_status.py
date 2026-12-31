"""Read-only, bounded overview for the loopback monitor."""

import sqlite3
import channel_agent as agents
import community_store as cs
import community_worker as worker


def overview(links):
    result = dict(
        paused=worker.stop_file().exists(),
        channels=[],
        posts=[],
        comments=[],
        events=[],
    )
    if not (cs.root() / "community.db").is_file():
        return result
    try:
        with cs.db(True) as c:
            names = {}
            for l in links:
                if not l.get("active"):
                    continue
                cid = l["channel"]
                names[cid] = l["alias"]
                try:
                    persona = agents.load(l)
                    name = persona["name"]
                    voice = persona["voice"][:200]
                except (OSError, KeyError, ValueError, TypeError):
                    name = "Chưa có hồ sơ hợp lệ"
                    voice = ""

                def counts(table):
                    return dict(
                        c.execute(
                            "select state,count(*) from "
                            + table
                            + " where channel=? group by state",
                            (cid,),
                        )
                    )

                posts = counts("posts")
                comments = counts("comments")
                issues = sum(
                    group.get(k, 0)
                    for group in (posts, comments)
                    for k in ("dang_gui", "loi", "can_doi_chieu")
                )
                result["channels"].append(
                    dict(
                        alias=l["alias"],
                        name=name,
                        voice=voice,
                        posts=posts,
                        comments=comments,
                        issues=issues,
                    )
                )
                for key, query in (
                    (
                        "posts",
                        "select id,batch,at,state,substr(body,1,120) body,detail,updated from posts where channel=? order by at desc limit 80",
                    ),
                    (
                        "comments",
                        "select id,vid,category,action,state,substr(body,1,110) body,substr(reply,1,165) reply,detail,updated from comments where channel=? order by updated desc,id desc limit 60",
                    ),
                    (
                        "events",
                        "select at,kind,ref,state,detail from log where channel=? order by id desc limit 30",
                    ),
                ):
                    result[key].extend(
                        dict(x, alias=names[cid]) for x in c.execute(query, (cid,))
                    )
            result["events"].sort(key=lambda x: x["at"], reverse=True)
            result["posts"].sort(key=lambda x: (x["state"] != "cho_dang", x["at"]))
            result["comments"].sort(key=lambda x: x["updated"], reverse=True)
    except (sqlite3.Error, ValueError, OSError, KeyError, TypeError):
        result["error"] = (
            "Không đọc được dữ liệu cộng đồng. Kiểm tra lại nhật ký và cơ sở dữ liệu."
        )
    return result
