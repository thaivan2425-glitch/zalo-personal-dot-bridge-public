"""Grouped Read-Only (4 tools, 66 actions) and Write/Action (8 tools, 93 actions) MCP tools for full zca-js 2.4.0 coverage."""
from __future__ import annotations
import json
from typing import Any, Callable

RO_ANNOTATIONS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": True,
}

WRITE_ANNOTATIONS = {
    "readOnlyHint": False,
    "destructiveHint": False,
    "idempotentHint": False,
    "openWorldHint": True,
}

DESTRUCTIVE_ANNOTATIONS = {
    "readOnlyHint": False,
    "destructiveHint": True,
    "idempotentHint": False,
    "openWorldHint": True,
}

ZALO_EXTENDED_RO_TOOLS: list[dict[str, Any]] = [
    {
        "name": "zalo_user_lookup",
        "description": (
            "Tra cứu mở rộng người dùng & tài khoản Zalo Personal (chỉ đọc): "
            "find_by_phone (tìm theo SĐT), find_by_phones, find_by_username, user_info, "
            "extra_friend_info, last_online, friend_onlines, alias_list (tên gợi nhớ), "
            "close_friends, account_info, biz_account, devices, qr, related_groups (nhóm chung), "
            "full_avatar, avatar_urls, avatar_list, encrypt_global_id, decrypt_global_id."
        ),
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "find_by_phone", "find_by_phones", "find_by_username", "user_info",
                        "extra_friend_info", "last_online", "friend_onlines", "alias_list",
                        "close_friends", "account_info", "biz_account", "devices", "qr",
                        "related_groups", "full_avatar", "avatar_urls", "avatar_list",
                        "encrypt_global_id", "decrypt_global_id",
                    ],
                },
                "phone": {"type": "string"},
                "phones": {"type": "array", "items": {"type": "string"}},
                "username": {"type": "string"},
                "user_id": {"type": "string"},
                "user_ids": {"type": "array", "items": {"type": "string"}},
                "global_id": {"type": "string"},
                "global_ids": {"type": "array", "items": {"type": "string"}},
                "count": {"type": "integer", "minimum": 1, "maximum": 500, "default": 100},
                "page": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_group_inspect",
        "description": (
            "Tra cứu sâu thông tin nhóm Zalo (chỉ đọc): group_info, extra_group_info, "
            "members_info (truyền group_id tự lấy tên thành viên hoặc member_ids), "
            "pending_members, blocked_members, link_info (xem nhóm từ link zalo.me/g/...), "
            "link_detail, invite_boxes, invite_box_info, chat_history, cloud_messages."
        ),
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "group_info", "extra_group_info", "members_info", "pending_members",
                        "blocked_members", "link_info", "link_detail", "invite_boxes",
                        "invite_box_info", "chat_history", "cloud_messages",
                    ],
                },
                "group_id": {"type": "string"},
                "group_ids": {"type": "array", "items": {"type": "string"}},
                "member_ids": {"type": "array", "items": {"type": "string"}},
                "link": {"type": "string"},
                "last_msg_id": {"type": "string"},
                "is_old": {"type": "boolean"},
                "is_oa": {"type": "boolean"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 300, "default": 100},
                "count": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "page": {"type": "integer", "minimum": 1, "default": 1},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_board_and_reminders",
        "description": (
            "Đọc Bảng tin nhóm (ghim/ghi chú/poll), Nhắc hẹn (Reminder) và Bình chọn (Poll) (chỉ đọc): "
            "list_board, friend_board, list_reminders, get_reminder, reminder_responses, get_poll."
        ),
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "list_board", "friend_board", "list_reminders",
                        "get_reminder", "reminder_responses", "get_poll",
                    ],
                },
                "kind": {"type": "string", "enum": ["direct", "group"], "default": "group"},
                "thread": {"type": "string"},
                "group_id": {"type": "string"},
                "reminder_id": {"type": "string"},
                "poll_id": {"type": "integer"},
                "page": {"type": "integer", "minimum": 1, "default": 1},
                "count": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_chat_org_read",
        "description": (
            "Đọc tổ chức hội thoại, nhãn phân loại, ghim, tắt tiếng, lưu trữ, ẩn (đã che PIN), tự xóa, "
            "lời mời kết bạn, tin nhắn nhanh, auto-reply, danh mục Zalo Biz, ngân hàng, phân tích/quét an toàn link (parse_link, scan_url), "
            "sticker/Giphy (stickers, search_stickers, sticker_detail, sticker_categories, sticker_category_detail, sticker_category_info, "
            "sticker_keywords, tenor_sticker_mapping, search_gif, giphy_categories, giphy_dictionaries, giphy_trending), settings (chỉ đọc)."
        ),
        "annotations": RO_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "labels", "pinned", "muted", "archived", "hidden", "auto_delete",
                        "sent_friend_requests", "friend_recommendations", "friend_request_status",
                        "quick_messages", "auto_replies", "catalogs", "products",
                        "banks", "bank_accounts", "parse_link", "scan_url",
                        "stickers", "search_stickers", "sticker_detail", "sticker_categories",
                        "sticker_category_detail", "sticker_category_info", "sticker_keywords",
                        "tenor_sticker_mapping", "search_gif", "giphy_categories",
                        "giphy_dictionaries", "giphy_trending", "settings",
                    ],
                },
                "user_id": {"type": "string"},
                "catalog_id": {"type": "string"},
                "link": {"type": "string"},
                "keyword": {"type": "string"},
                "sticker_id": {"type": "integer"},
                "sticker_ids": {"type": "array", "items": {"type": "integer"}},
                "cate_id": {"type": "integer"},
                "category_id": {"type": "integer"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "page": {"type": "integer", "minimum": 0, "default": 1},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
]

ZALO_EXTENDED_SEND_TOOLS: list[dict[str, Any]] = [
    {
        "name": "zalo_send_rich",
        "description": (
            "Gửi nội dung phong phú & tương tác tin nhắn Zalo (chịu Kill Switch): "
            "forward, send_link, send_card, send_sticker, send_voice, send_video, send_bank_card, "
            "upload_attachment (data_base64/file_url), delete_message (confirm=true), typing, "
            "mark_seen, mark_delivered, mark_unread, unmark_unread, send_report (confirm=true)."
        ),
        "annotations": DESTRUCTIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "forward", "send_link", "send_card", "send_sticker",
                        "send_voice", "send_video", "send_bank_card", "upload_attachment",
                        "delete_message", "typing", "mark_seen", "mark_delivered",
                        "mark_unread", "unmark_unread", "send_report",
                    ],
                },
                "kind": {"type": "string", "enum": ["direct", "group"], "default": "direct"},
                "thread": {"type": "string"},
                "thread_ids": {"type": "array", "items": {"type": "string"}},
                "message": {"type": "string"},
                "msg": {"type": "string"},
                "link": {"type": "string"},
                "user_id": {"type": "string"},
                "phone": {"type": "string"},
                "sticker_id": {"type": "integer"},
                "cate_id": {"type": "integer"},
                "sticker_type": {"type": "integer"},
                "voice_url": {"type": "string"},
                "video_url": {"type": "string"},
                "thumbnail_url": {"type": "string"},
                "duration": {"type": "integer"},
                "width": {"type": "integer"},
                "height": {"type": "integer"},
                "bin_bank": {"type": "string"},
                "account_number": {"type": "string"},
                "account_name": {"type": "string"},
                "filename": {"type": "string"},
                "data_base64": {"type": "string"},
                "file_url": {"type": "string"},
                "ttl": {"type": "integer"},
                "msg_id": {"type": "string"},
                "cli_msg_id": {"type": "string"},
                "uid_from": {"type": "string"},
                "only_me": {"type": "boolean", "default": True},
                "is_seen": {"type": "boolean", "default": False},
                "messages": {"type": "array", "items": {"type": "object"}},
                "reference": {"type": "object"},
                "reason": {"type": "string", "description": "sensitive|annoy|fraud|other cho send_report."},
                "content": {"type": "string", "description": "Nội dung báo cáo nếu reason=other."},
                "confirm": {"type": "boolean", "default": False},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_reminders",
        "description": "Tạo, sửa, xóa Nhắc hẹn Zalo 1-1/nhóm (chịu Kill Switch): create, edit, remove (confirm=true).",
        "annotations": WRITE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["create", "edit", "remove", "reminder_create", "reminder_edit", "reminder_remove"]},
                "kind": {"type": "string", "enum": ["direct", "group"], "default": "group"},
                "thread": {"type": "string"},
                "group_id": {"type": "string"},
                "title": {"type": "string"},
                "emoji": {"type": "string"},
                "start_time": {"type": ["string", "integer"]},
                "repeat": {"type": "string", "enum": ["none", "daily", "weekly", "monthly"]},
                "topic_id": {"type": "string"},
                "reminder_id": {"type": "string"},
                "confirm": {"type": "boolean", "default": False},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_polls_notes",
        "description": "Tạo/tương tác Bình chọn (Poll) và Ghi chú/Ghim nhóm (chịu Kill Switch): poll_create, poll_add_options, poll_vote, poll_lock (confirm=true), poll_share, note_create, note_edit.",
        "annotations": WRITE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["poll_create", "poll_add_options", "poll_vote", "poll_lock", "poll_share", "note_create", "note_edit"],
                },
                "group_id": {"type": "string"},
                "thread": {"type": "string"},
                "question": {"type": "string"},
                "options": {"type": "array", "items": {"type": ["string", "object"]}},
                "expired_time": {"type": ["string", "integer"]},
                "allow_multi_choices": {"type": "boolean"},
                "allow_add_new_option": {"type": "boolean"},
                "hide_vote_preview": {"type": "boolean"},
                "is_anonymous": {"type": "boolean"},
                "poll_id": {"type": "integer"},
                "option_ids": {"type": "array", "items": {"type": "integer"}},
                "voted_option_ids": {"type": "array", "items": {"type": "integer"}},
                "title": {"type": "string"},
                "topic_id": {"type": "string"},
                "pin": {"type": "boolean"},
                "confirm": {"type": "boolean", "default": False},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_chat_org",
        "description": (
            "Quản lý tổ chức hội thoại Zalo (chịu Kill Switch): set_alias, remove_alias, set_mute, "
            "set_pinned, set_archived, set_auto_delete, set_hidden (confirm=true), "
            "delete_chat (confirm=true + danger_confirm='DELETE_CHAT'), update_labels, "
            "quick_message_add/update/remove, auto_reply_create/update/delete."
        ),
        "annotations": DESTRUCTIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "set_alias", "remove_alias", "set_mute", "set_pinned",
                        "set_archived", "set_auto_delete", "set_hidden", "delete_chat", "update_labels",
                        "quick_message_add", "quick_message_update", "quick_message_remove",
                        "auto_reply_create", "auto_reply_update", "auto_reply_delete",
                    ],
                },
                "kind": {"type": "string", "enum": ["direct", "group"], "default": "direct"},
                "thread": {"type": "string"},
                "thread_ids": {"type": "array", "items": {"type": "string"}},
                "user_id": {"type": "string"},
                "alias": {"type": "string"},
                "mute_action": {"type": "string", "enum": ["mute", "unmute"]},
                "duration": {"type": ["string", "integer"]},
                "pinned": {"type": "boolean"},
                "archived": {"type": "boolean"},
                "hidden": {"type": "boolean"},
                "ttl": {"type": ["string", "integer"]},
                "owner_id": {"type": "string"},
                "cli_msg_id": {"type": "string"},
                "global_msg_id": {"type": "string"},
                "label_data": {"type": "array", "items": {"type": "object"}},
                "version": {"type": "integer"},
                "keyword": {"type": "string"},
                "title": {"type": "string"},
                "item_id": {"type": "integer"},
                "item_ids": {"type": "array", "items": {"type": "integer"}},
                "id": {"type": "integer"},
                "content": {"type": "string"},
                "is_enable": {"type": "boolean"},
                "start_time": {"type": "integer"},
                "end_time": {"type": "integer"},
                "scope": {"type": ["string", "integer"]},
                "uids": {"type": "array", "items": {"type": "string"}},
                "confirm": {"type": "boolean", "default": False},
                "danger_confirm": {"type": "string"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_friends",
        "description": (
            "Quản lý kết bạn & chặn Zalo (chịu Kill Switch): send_request, accept, reject, undo_request, "
            "block (confirm=true), unblock, remove (confirm=true), block_view_feed (confirm=true)."
        ),
        "annotations": DESTRUCTIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "send_request", "accept", "reject", "undo_request",
                        "block", "unblock", "remove", "block_view_feed",
                        "friend_send_request", "friend_accept", "friend_reject", "friend_undo_request",
                        "friend_block", "friend_unblock", "friend_remove", "friend_block_view_feed",
                    ],
                },
                "user_id": {"type": "string"},
                "message": {"type": "string"},
                "block": {"type": "boolean", "default": True},
                "confirm": {"type": "boolean", "default": False},
            },
            "required": ["action", "user_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_groups",
        "description": (
            "Quản lý toàn diện nhóm Zalo (chịu Kill Switch): create, rename, change_avatar, add_members, "
            "remove_members (confirm=true), invite_to_groups, add_deputy, remove_deputy, update_settings, "
            "enable_link, disable_link, join_link, join_invite_box, delete_invite_box, review_pending, "
            "block_member (confirm=true), unblock_member, leave (confirm=true), upgrade_community (confirm=true), "
            "change_owner (confirm=true + danger_confirm='CHANGE_OWNER'), disperse (confirm=true + danger_confirm='DISPERSE_GROUP')."
        ),
        "annotations": DESTRUCTIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "create", "rename", "change_avatar", "add_members", "remove_members", "invite_to_groups",
                        "add_deputy", "remove_deputy", "update_settings", "enable_link", "disable_link",
                        "join_link", "join_invite_box", "delete_invite_box", "review_pending",
                        "block_member", "unblock_member", "leave", "upgrade_community", "change_owner", "disperse",
                        "group_create", "group_rename", "group_change_avatar", "group_add_members", "group_remove_members",
                        "group_invite_to_groups", "group_add_deputy", "group_remove_deputy",
                        "group_update_settings", "group_enable_link", "group_disable_link",
                        "group_join_link", "group_join_invite_box", "group_delete_invite_box",
                        "group_review_pending", "group_block_member", "group_unblock_member", "group_leave",
                        "group_upgrade_community", "group_change_owner", "group_disperse",
                    ],
                },
                "group_id": {"type": "string"},
                "group_ids": {"type": "array", "items": {"type": "string"}},
                "name": {"type": "string"},
                "user_id": {"type": "string"},
                "member_ids": {"type": "array", "items": {"type": "string"}},
                "link": {"type": "string"},
                "filename": {"type": "string"},
                "data_base64": {"type": "string"},
                "file_url": {"type": "string"},
                "settings": {"type": "object"},
                "approve": {"type": "boolean", "default": True},
                "block_future_invite": {"type": "boolean", "default": False},
                "silent": {"type": "boolean", "default": False},
                "confirm": {"type": "boolean", "default": False},
                "danger_confirm": {"type": "string"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_business",
        "description": (
            "Quản lý Zalo Business Catalog, Sản phẩm và Tài khoản Ngân hàng (chịu Kill Switch): "
            "catalog_register, catalog_create/update/delete, product_upload_photo, product_create/update/delete, "
            "bank_account_create/update/delete."
        ),
        "annotations": WRITE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "catalog_register", "catalog_create", "catalog_update", "catalog_delete",
                        "product_upload_photo", "product_create", "product_update", "product_delete",
                        "bank_account_create", "bank_account_update", "bank_account_delete",
                    ],
                },
                "enable": {"type": "boolean", "default": True},
                "catalog_id": {"type": "string"},
                "name": {"type": "string"},
                "product_id": {"type": "string"},
                "product_ids": {"type": "array", "items": {"type": "string"}},
                "product_name": {"type": "string"},
                "price": {"type": "string"},
                "description": {"type": "string"},
                "create_time": {"type": "integer"},
                "product_photos": {"type": "array", "items": {"type": "string"}},
                "filename": {"type": "string"},
                "data_base64": {"type": "string"},
                "file_url": {"type": "string"},
                "account_id": {"type": "integer"},
                "bin_bank": {"type": "string"},
                "account_number": {"type": "string"},
                "account_name": {"type": "string"},
                "is_default": {"type": "boolean", "default": False},
                "confirm": {"type": "boolean", "default": False},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "zalo_manage_account",
        "description": (
            "Quản lý hồ sơ, avatar, cài đặt quyền riêng tư & phiên tài khoản Zalo (chịu Kill Switch + xác nhận nghiêm ngặt): "
            "update_bio (confirm=true), update_profile (confirm=true), change_avatar (confirm=true), reuse_avatar (confirm=true), "
            "delete_avatar (confirm=true), update_settings (confirm=true), update_lang (confirm=true), "
            "active_status, keep_alive, lost_focus, "
            "update_hidden_pin (confirm=true + danger_confirm='UPDATE_PIN'), "
            "reset_hidden_pin (confirm=true + danger_confirm='RESET_PIN'), "
            "logout (confirm=true + danger_confirm='LOGOUT_ZALO')."
        ),
        "annotations": DESTRUCTIVE_ANNOTATIONS,
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "update_bio", "update_profile", "change_avatar", "reuse_avatar", "delete_avatar",
                        "update_settings", "update_lang", "active_status", "keep_alive", "lost_focus",
                        "update_hidden_pin", "reset_hidden_pin", "logout",
                        "account_update_bio", "account_update_profile", "account_change_avatar",
                        "account_reuse_avatar", "account_delete_avatar", "account_update_settings",
                        "account_update_lang", "account_active_status", "account_keep_alive",
                        "account_lost_focus", "account_update_hidden_pin", "account_reset_hidden_pin", "account_logout",
                    ],
                },
                "bio": {"type": "string"},
                "profile": {"type": "object", "description": "{name, dob: 'YYYY-MM-DD', gender: 0|1}."},
                "biz": {"type": "object"},
                "filename": {"type": "string"},
                "data_base64": {"type": "string"},
                "file_url": {"type": "string"},
                "photo_id": {"type": "string"},
                "photo_ids": {"type": "array", "items": {"type": "string"}},
                "setting_type": {"type": "string"},
                "value": {"type": "integer"},
                "language": {"type": "string", "enum": ["VI", "EN"]},
                "active": {"type": "boolean"},
                "pin": {"type": "string"},
                "confirm": {"type": "boolean", "default": False},
                "danger_confirm": {"type": "string"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
]

_RO_TOOL_NAMES = {t["name"] for t in ZALO_EXTENDED_RO_TOOLS}
_SEND_TOOL_NAMES = {t["name"] for t in ZALO_EXTENDED_SEND_TOOLS}

_ACTION_ALIASES: dict[tuple[str, str], str] = {
    ("zalo_manage_reminders", "create"): "reminder_create",
    ("zalo_manage_reminders", "edit"): "reminder_edit",
    ("zalo_manage_reminders", "remove"): "reminder_remove",
    ("zalo_manage_friends", "send_request"): "friend_send_request",
    ("zalo_manage_friends", "accept"): "friend_accept",
    ("zalo_manage_friends", "reject"): "friend_reject",
    ("zalo_manage_friends", "undo_request"): "friend_undo_request",
    ("zalo_manage_friends", "block"): "friend_block",
    ("zalo_manage_friends", "unblock"): "friend_unblock",
    ("zalo_manage_friends", "remove"): "friend_remove",
    ("zalo_manage_friends", "block_view_feed"): "friend_block_view_feed",
    ("zalo_manage_groups", "create"): "group_create",
    ("zalo_manage_groups", "rename"): "group_rename",
    ("zalo_manage_groups", "change_avatar"): "group_change_avatar",
    ("zalo_manage_groups", "add_members"): "group_add_members",
    ("zalo_manage_groups", "remove_members"): "group_remove_members",
    ("zalo_manage_groups", "invite_to_groups"): "group_invite_to_groups",
    ("zalo_manage_groups", "add_deputy"): "group_add_deputy",
    ("zalo_manage_groups", "remove_deputy"): "group_remove_deputy",
    ("zalo_manage_groups", "update_settings"): "group_update_settings",
    ("zalo_manage_groups", "enable_link"): "group_enable_link",
    ("zalo_manage_groups", "disable_link"): "group_disable_link",
    ("zalo_manage_groups", "join_link"): "group_join_link",
    ("zalo_manage_groups", "join_invite_box"): "group_join_invite_box",
    ("zalo_manage_groups", "delete_invite_box"): "group_delete_invite_box",
    ("zalo_manage_groups", "review_pending"): "group_review_pending",
    ("zalo_manage_groups", "block_member"): "group_block_member",
    ("zalo_manage_groups", "unblock_member"): "group_unblock_member",
    ("zalo_manage_groups", "leave"): "group_leave",
    ("zalo_manage_groups", "upgrade_community"): "group_upgrade_community",
    ("zalo_manage_groups", "change_owner"): "group_change_owner",
    ("zalo_manage_groups", "disperse"): "group_disperse",
    ("zalo_manage_account", "update_bio"): "account_update_bio",
    ("zalo_manage_account", "update_profile"): "account_update_profile",
    ("zalo_manage_account", "change_avatar"): "account_change_avatar",
    ("zalo_manage_account", "reuse_avatar"): "account_reuse_avatar",
    ("zalo_manage_account", "delete_avatar"): "account_delete_avatar",
    ("zalo_manage_account", "update_settings"): "account_update_settings",
    ("zalo_manage_account", "update_lang"): "account_update_lang",
    ("zalo_manage_account", "active_status"): "account_active_status",
    ("zalo_manage_account", "keep_alive"): "account_keep_alive",
    ("zalo_manage_account", "lost_focus"): "account_lost_focus",
    ("zalo_manage_account", "update_hidden_pin"): "account_update_hidden_pin",
    ("zalo_manage_account", "reset_hidden_pin"): "account_reset_hidden_pin",
    ("zalo_manage_account", "logout"): "account_logout",
}


def is_extended_ro_tool(name: str) -> bool:
    return name in _RO_TOOL_NAMES


def is_extended_send_tool(name: str) -> bool:
    return name in _SEND_TOOL_NAMES


def handle_zalo_extended_ro(
    name: str,
    args: dict[str, Any],
    post_bridge_fn: Callable[[str, dict[str, Any], int], Any],
) -> list[dict[str, str]]:
    raw_action = str(args.get("action") or "").strip()
    if not raw_action:
        raise ValueError(f"Missing required parameter 'action' for {name}")
    params = {k: v for k, v in args.items() if k != "action" and v is not None}
    res = post_bridge_fn("/zca/read", {"action": raw_action, "params": params}, 25)
    return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]


def handle_zalo_extended_send(
    name: str,
    args: dict[str, Any],
    post_bridge_fn: Callable[[str, dict[str, Any], int], Any],
) -> list[dict[str, str]]:
    raw_action = str(args.get("action") or "").strip()
    if not raw_action:
        raise ValueError(f"Missing required parameter 'action' for {name}")
    action = _ACTION_ALIASES.get((name, raw_action), raw_action)
    params = {k: v for k, v in args.items() if k != "action" and v is not None}
    res = post_bridge_fn("/zca/action", {"action": action, "params": params}, 35)
    return [{"type": "text", "text": json.dumps(res, ensure_ascii=False, separators=(",", ":"))}]
