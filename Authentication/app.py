from flask import Flask
from management_admin import (
    statistic,
    review_parameter_request,
    get_parameter_requests,
    get_parameters,
    upload_parameters,
    admin_users,
    admin_review_user,
    admin_delete_user,
    admin_set_role,
    admin_parameters,
    admin_add_parameter,
    admin_edit_parameter,
    admin_delete_parameter,
)
from management_user import (
    login,
    register_user,
    get_user_replicas,
    get_services,
    request_parameter,
    me,
)

app = Flask(__name__)
app.add_url_rule("/api/register_user", view_func=register_user, methods=["POST"])
app.add_url_rule("/api/login", view_func=login, methods=["POST"])
app.add_url_rule("/api/me", view_func=me, methods=["GET"])
app.add_url_rule("/api/user_replicas", view_func=get_user_replicas, methods=["GET"])
app.add_url_rule("/api/services", view_func=get_services, methods=["GET"])
app.add_url_rule("/api/request_parameter", view_func=request_parameter, methods=["POST"])
app.add_url_rule("/api/count_request", view_func=statistic, methods=["GET"])
app.add_url_rule("/api/review_parameter_request",view_func=review_parameter_request,methods=["POST"],)
app.add_url_rule("/api/parameter_requests", view_func=get_parameter_requests, methods=["GET"])
app.add_url_rule("/api/parameters", view_func=get_parameters, methods=["GET"])
app.add_url_rule("/api/upload_parameters", view_func=upload_parameters, methods=["POST"])
# pagine admin Users e DR parameters
app.add_url_rule("/api/admin/users", view_func=admin_users, methods=["GET"])
app.add_url_rule("/api/admin/review_user", view_func=admin_review_user, methods=["POST"])
app.add_url_rule("/api/admin/users/<user_id>", view_func=admin_delete_user, methods=["DELETE"])
app.add_url_rule("/api/admin/set_role", view_func=admin_set_role, methods=["POST"])
app.add_url_rule("/api/admin/parameters", view_func=admin_parameters, methods=["GET"])
app.add_url_rule("/api/admin/parameters", view_func=admin_add_parameter, methods=["POST"])
app.add_url_rule("/api/admin/parameters/<name>", view_func=admin_edit_parameter, methods=["PUT"])
app.add_url_rule("/api/admin/parameters/<name>", view_func=admin_delete_parameter, methods=["DELETE"])

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5005, debug=True)
