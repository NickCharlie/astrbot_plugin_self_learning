"""
社交关系蓝图 - 处理社交关系分析相关路由
"""
from ..compat import Blueprint, request, jsonify
try:
    from ...utils.logging_utils import get_astrbot_logger
except ImportError:  # 以顶层包（utils.*）导入时退回绝对路径
    from utils.logging_utils import get_astrbot_logger

logger = get_astrbot_logger()

from ..dependencies import get_container
from ..services.social_service import SocialService
from ..services.graph_share_service import GraphShareService
from ..middleware.auth import require_auth
from ..utils.response import success_response, error_response

social_bp = Blueprint('social', __name__, url_prefix='/api')


@social_bp.route("/social_relations/<group_id>", methods=["GET"])
@require_auth
async def get_social_relations(group_id: str):
    """获取指定群组的社交关系分析数据"""
    try:
        container = get_container()
        social_service = SocialService(container)
        relations_data = await social_service.get_social_relations(group_id)

        return jsonify(relations_data), 200

    except Exception as e:
        logger.error(f"获取社交关系失败: {e}", exc_info=True)
        return jsonify({
            "group_id": group_id,
            "relations": [],
            "members": [],
            "error": "请求处理失败，请稍后重试"
        }), 500


@social_bp.route("/social_relations/groups", methods=["GET"])
@require_auth
async def get_available_groups_for_social_analysis():
    """获取可用于社交关系分析的群组列表"""
    try:
        container = get_container()
        social_service = SocialService(container)
        groups = await social_service.get_available_groups()

        return jsonify({
            "success": True,
            "groups": groups,
            "total": len(groups)
        }), 200

    except Exception as e:
        logger.error(f"获取可用群组列表失败: {e}", exc_info=True)
        return error_response("请求处理失败，请稍后重试", 500)


@social_bp.route("/social_relations/<group_id>/analyze", methods=["POST"])
@require_auth
async def trigger_social_relation_analysis(group_id: str):
    """触发群组社交关系分析"""
    try:
        container = get_container()
        social_service = SocialService(container)
        success, message = await social_service.trigger_analysis(group_id)

        if success:
            return jsonify({
                "success": True,
                "message": message
            }), 200
        else:
            # 分析完成但无结果（数据不足等），返回200而非500
            return jsonify({
                "success": False,
                "message": message
            }), 200

    except Exception as e:
        logger.error(f"触发社交关系分析失败: {e}", exc_info=True)
        return jsonify({
            "success": False,
            "error": "请求处理失败，请稍后重试"
        }), 500


@social_bp.route("/social_relations/<group_id>/clear", methods=["DELETE"])
@require_auth
async def clear_group_social_relations(group_id: str):
    """清空群组社交关系数据"""
    try:
        container = get_container()
        social_service = SocialService(container)
        success, message = await social_service.clear_relations(group_id)

        if success:
            return jsonify({
                "success": True,
                "message": message
            }), 200
        else:
            return jsonify({
                "success": False,
                "error": message
            }), 500

    except Exception as e:
        logger.error(f"清空社交关系数据失败: {e}", exc_info=True)
        return jsonify({
            "success": False,
            "error": "请求处理失败，请稍后重试"
        }), 500


@social_bp.route("/social_relations/<group_id>/user/<user_id>", methods=["GET"])
@require_auth
async def get_user_social_relations(group_id: str, user_id: str):
    """获取指定用户的社交关系"""
    try:
        container = get_container()
        social_service = SocialService(container)
        user_relations = await social_service.get_user_relations(group_id, user_id)

        return jsonify(user_relations), 200

    except Exception as e:
        logger.error(f"获取用户社交关系失败: {e}", exc_info=True)
        return jsonify({
            "user_id": user_id,
            "relations": [],
            "error": "请求处理失败，请稍后重试"
        }), 500


@social_bp.route("/social_relations/<group_id>/share", methods=["POST"])
@require_auth
async def create_group_social_graph_share(group_id: str):
    """创建群组社交图谱分享链接（仅管理员可创建）。"""
    try:
        data = await request.get_json(silent=True) or {}
        expires_hours = data.get("expires_hours", 168)
        min_hours = GraphShareService.MIN_EXPIRES_HOURS
        max_hours = GraphShareService.MAX_EXPIRES_HOURS

        try:
            expires_hours = int(expires_hours)
        except (TypeError, ValueError):
            return jsonify({"success": False, "error": "expires_hours 必须是整数"}), 400

        if expires_hours < min_hours or expires_hours > max_hours:
            return jsonify(
                {
                    "success": False,
                    "error": f"expires_hours 必须在 {min_hours}~{max_hours} 之间",
                }
            ), 400

        container = get_container()
        share_service = GraphShareService(container)
        share = share_service.create_share(group_id=group_id, expires_hours=expires_hours)

        share_path = f"/graph/share/{share['token']}"
        share_url = f"{request.url_root.rstrip('/')}{share_path}"

        return jsonify(
            {
                "success": True,
                "data": {
                    "group_id": group_id,
                    "share_url": share_url,
                    "share_path": share_path,
                    "token": share["token"],
                    "expires_hours": share["expires_hours"],
                    "expires_at": share["expires_at_iso"],
                },
            }
        ), 200

    except Exception as e:
        logger.error(f"创建社交图谱分享链接失败: {e}", exc_info=True)
        return jsonify({"success": False, "error": "请求处理失败，请稍后重试"}), 500
