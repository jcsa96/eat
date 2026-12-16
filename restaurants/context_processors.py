from .access import is_owner
from .models import Recommendation


def pending_suggestions(request):
    """How many friends' recommendations wait for approval, for the owner's menu."""
    if not hasattr(request, "user") or not is_owner(request.user):
        return {}
    return {"pending_suggestions": Recommendation.objects.filter(status=Recommendation.Status.PENDING).count()}
