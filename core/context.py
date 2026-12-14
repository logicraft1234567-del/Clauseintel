ICONS = {
 "home": "M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z", "files": "M7 3h7l5 5v13H7zM14 3v5h5", "upload": "M12 16V4m0 0l-4 4m4-4l4 4M4 16v4h16v-4",
 "shield": "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z", "graph": "M6 6a2 2 0 1 0 0 .01M18 8a2 2 0 1 0 0 .01M12 18a2 2 0 1 0 0 .01M7.5 7l3.5 9M16.5 9.5L13 16.5M8 6.5l8 1.5",
 "clock": "M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z", "swords": "M4 4l9 9m-3 0l-6 6m9-9l7-7M13 13l4 4m-1-1l4 4", "compare": "M8 3v18M16 3v18M3 8h5M16 16h5",
 "chat": "M4 5h16v11H9l-5 4z", "report": "M6 3h9l4 4v14H6zM9 12h7M9 16h7M9 8h3", "bell": "M6 9a6 6 0 1 1 12 0c0 6 2 7 2 7H4s2-1 2-7zM10 20a2 2 0 0 0 4 0",
 "flask": "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3", "users": "M16 19v-1a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v1M10 11a3 3 0 1 0 0-.01M20 19v-1a3 3 0 0 0-2-2.8M16 3.2a3 3 0 0 1 0 5.6",
 "cog": "M12 15a3 3 0 1 0 0-.01M19 12l2-1-1-3-2 .5-1.5-1.5L16 5l-3-1-1 2h-2L9 4 6 5l.5 2L5 8.5 3 8l-1 3 2 1v2l-2 1 1 3 2-.5 1.5 1.5L8 19l3 1 1-2h2l1 2 3-1-.5-2 1.5-1.5 2 .5 1-3-2-1z",
 "user": "M12 12a4 4 0 1 0 0-.01M4 21a8 8 0 0 1 16 0", "help": "M9 9a3 3 0 1 1 4 2.8c-.7.4-1 .9-1 1.7M12 17v.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0z", "out": "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
}
APP_NAV = [("Overview", [("/app/", "Dashboard", "home"), ("/app/contracts/", "Contract library", "files"), ("/app/upload/", "Upload", "upload")]),
           ("Intelligence", [("/app/risks/", "Risk intelligence", "shield"), ("/app/graph/", "Intelligence graph", "graph"), ("/app/obligations/", "Obligations", "clock"), ("/app/conflicts/", "Conflicts", "swords"),
                             ("/app/compare/", "Version comparison", "compare"), ("/app/assistant/", "Assistant", "chat")]),
           ("Workspace", [("/app/reports/", "Reports", "report"), ("/app/notifications/", "Notifications", "bell"), ("/app/evaluation/", "Evaluation", "flask"), ("/app/team/", "Team", "users"), ("/app/settings/", "Settings", "cog")])]


def shell(request):
    ws = getattr(request, "ws", None)
    nav = [(g, [(u, l, ICONS[i], (request.path == u if u == "/app/" else request.path.startswith(u))) for u, l, i in items]) for g, items in APP_NAV]
    unread = 0
    if getattr(request, "ws", None) and request.user.is_authenticated:
        from .models import Notification
        unread = Notification.objects.filter(workspace=request.ws, read=0).count()
    from django.contrib.messages import get_messages
    flash = [{"t": m.message, "k": "bad" if m.level_tag == "error" else "ok"} for m in get_messages(request)] if hasattr(request, "_messages") else []
    return {"messages_json": flash, "messages": flash, "app_nav": nav, "icons": ICONS, "unread": unread, "nav": [("/product/", "Platform"), ("/features/", "Features"), ("/how-it-works/", "How it works"), ("/security/", "Security"), ("/evaluation/", "Evaluation"), ("/support/", "Contact")], "ws": ws, "role": getattr(request, "role", None), "memberships": getattr(request, "memberships", []),
            "can_write": getattr(request, "role", None) in ("member", "admin", "owner"), "can_admin": getattr(request, "role", None) in ("admin", "owner")}
