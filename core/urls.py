from django.urls import path
from . import views as v

urlpatterns = [
    path("", v.home, name="home"), path("login/", v.login_view, name="login"), path("register/", v.register_view, name="register"), path("logout/", v.logout_view, name="logout"),
    *[path(f"{p}/", v.info, {"page": p}, name=p) for p in ("product", "features", "how-it-works", "security", "evaluation", "support")],
    path("contact/", v.info, {"page": "support"}),
    path("app/", v.dashboard, name="dashboard"), path("app/contracts/", v.contracts, name="contracts"), path("app/contracts/<int:did>/", v.contract_detail, name="contract"),
    path("app/contracts/<int:did>/delete/", v.contract_delete), path("app/contracts/<int:did>/retry/", v.contract_retry), path("app/upload/", v.upload_page, name="upload"),
    path("app/risks/", v.risks_page, name="risks"), path("app/graph/", v.graph_page, name="graph"), path("app/obligations/", v.obligations_page, name="obligations"),
    path("app/conflicts/", v.conflicts_page, name="conflicts"), path("app/compare/", v.compare_page, name="compare"), path("app/assistant/", v.assistant_page, name="assistant"),
    path("app/reports/", v.reports_page, name="reports"), path("app/reports/<str:kind>.<str:fmt>", v.report_download), path("app/notifications/", v.notifications_page, name="notifications"),
    path("app/notifications/read/", v.notifications_read), path("app/team/", v.team_page, name="team"), path("app/team/action/", v.team_action), path("app/settings/", v.settings_page, name="settings"),
    path("app/settings/prefs/", v.settings_prefs), path("app/profile/", v.profile_page, name="profile"), path("app/evaluation/", v.evaluation_page, name="evaluation"),
    path("app/workspace/switch/", v.workspace_switch), path("app/workspace/create/", v.workspace_create), path("app/workspace/delete/", v.workspace_delete),
    path("app/api/upload", v.api_upload), path("app/api/doc-status", v.api_doc_status), path("app/api/demo", v.api_demo), path("app/api/graph", v.api_graph), path("app/api/ask", v.api_ask),
    path("app/api/conversation/<int:cid>", v.api_conversation), path("app/api/feedback/<int:mid>", v.api_feedback), path("app/api/obligation/<int:oid>", v.api_obligation), path("app/api/conflict/<int:cid>", v.api_conflict),
]
