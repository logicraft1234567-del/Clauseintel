from .models import Member

RANK = {"viewer": 1, "member": 2, "admin": 3, "owner": 4}


class WorkspaceMiddleware:
    """Attaches request.ws (current workspace) and request.role. The workspace is chosen from the session and always verified against membership."""
    def __init__(self, get_response): self.get_response = get_response

    def __call__(self, request):
        request.ws, request.role = None, None
        if request.user.is_authenticated:
            ms = list(Member.objects.filter(user=request.user).select_related("workspace").order_by("workspace_id"))
            wanted = request.session.get("ws")
            m = next((x for x in ms if x.workspace_id == wanted), ms[0] if ms else None)
            if m:
                request.ws, request.role, request.memberships = m.workspace, m.role, ms
                request.session["ws"] = m.workspace_id
        return self.get_response(request)
