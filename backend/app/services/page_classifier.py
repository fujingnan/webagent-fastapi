"""基于规则的页面分类器

本模块通过多层次的规则匹配，智能识别网页类型，为爬虫提供页面处理策略。
支持识别的页面类型：
- LOGIN: 登录页面，触发人工登录流程
- CONTENT_STREAM: 内容流页面，通常不继续扩展链接
- STATIC: 静态页面，如条款、隐私政策等
- THIRD_PARTY: 第三方页面，受白名单限制
- FUNCTIONAL: 功能性页面，默认可交互操作

分类策略：
1. URL 模式匹配 - 基于路径特征
2. DOM 元素分析 - 检测登录表单、媒体元素
3. 关键词匹配 - 标题和内容特征提取
4. 特殊站点适配 - 针对抖音等特殊网站优化
"""

from __future__ import annotations

import re
from typing import Final

from ..models import PageType

# ========== 登录页面识别规则 ==========

# 登录页面常见关键词（支持中英文）
LOGIN_KEYWORDS: Final[list[str]] = [
    "login", "sign in", "signin",  # 英文登录词
    "密码", "登录",                # 中文登录词
    "otp", "two-factor",           # 双因素认证
    "verify", "captcha", "recaptcha",  # 验证码相关
    "安全验证", "验证", "滑块", "拖动",     # 中文验证相关
]

# 密码输入框特征标识
PASSWORD_FIELD_MARKERS: Final[list[str]] = [
    "type=\"password\"",           # HTML 类型属性
    "name=\"password\"",           # 表单名称
    "autocomplete=\"current-password\"",  # 自动完成属性
    "placeholder=\"密码\"",        # 中文占位符
    "aria-label=\"密码\"",         # 无障碍标签
]

# 一次性密码/验证码字段特征
OTP_FIELD_MARKERS: Final[list[str]] = [
    "otp", "one-time", "一次性", "验证码",  # OTP 相关
    "two-factor", "2fa",               # 双因素认证
]

# 登录链接特征
LOGIN_LINK_MARKERS: Final[list[str]] = [
    "href=\"/login", "href='/login",  # 登录链接路径
    "account/login", "passport", "sso", # 账户、护照、单点登录
]

# 二维码登录特征
QR_LOGIN_MARKERS: Final[list[str]] = [
    "扫码登录", "二维码登录", "qrcode", "qr-login",
]

# 验证防护关键词
VERIFICATION_GUARD_KEYWORDS: Final[list[str]] = [
    "验证码", "安全验证", "人机验证", "请完成验证", 
    "请先验证", "人机校验",
]

# ========== 内容流页面识别规则 ==========

# 内容流特征关键词
STREAM_KEYWORDS: Final[list[str]] = [
    "feed", "timeline", "infinite", "stream", "followers",
]

# 静态页面关键词
STATIC_KEYWORDS: Final[list[str]] = [
    "terms", "privacy", "policy", "关于我们", "联系",
]

# 媒体元素正则模式
MEDIA_PATTERNS: Final[list[str]] = [r"<video", r"<audio", r"<iframe", r"data-ad"]

# 按钮元素匹配模式
BUTTON_PATTERN: Final[re.Pattern[str]] = re.compile(r"<(button|a)[^>]+>", re.IGNORECASE)

# 媒体页面按钮数量阈值
MEDIA_BUTTON_THRESHOLD: Final[int] = 6


def classify_page_type(url: str, title: str | None, text_snippet: str | None, html_snippet: str | None) -> PageType:
    """Return the most likely page type for downstream routing."""

    combined_text = f"{title or ''} {text_snippet or ''}".lower()
    html_lower = (html_snippet or "").lower()
    button_count = len(BUTTON_PATTERN.findall(html_lower))

    login_keyword_hits = sum(1 for keyword in LOGIN_KEYWORDS if keyword in combined_text)
    has_password_field = any(marker in html_lower for marker in PASSWORD_FIELD_MARKERS)
    has_otp_field = any(marker in html_lower for marker in OTP_FIELD_MARKERS)
    has_auth_form = "<form" in html_lower and ("method=\"post\"" in html_lower or "action=" in html_lower)
    has_login_link = any(marker in html_lower for marker in LOGIN_LINK_MARKERS)
    has_qr_login = any(marker in html_lower for marker in QR_LOGIN_MARKERS)

    lower_url = url.lower()
    login_url_hint = "login" in lower_url or "passport" in lower_url
    has_media = any(re.search(pattern, html_lower) for pattern in MEDIA_PATTERNS)
    has_verification_text = any(keyword in combined_text for keyword in VERIFICATION_GUARD_KEYWORDS)
    is_douyin_domain = "douyin.com" in lower_url

    if has_password_field and (login_keyword_hits or has_auth_form or has_login_link):
        return PageType.LOGIN

    if has_otp_field and (login_keyword_hits or has_auth_form):
        return PageType.LOGIN

    if login_keyword_hits and (has_auth_form or has_login_link or has_qr_login or login_url_hint):
        return PageType.LOGIN

    if login_keyword_hits >= 2:
        return PageType.LOGIN

    # 针对抖音等站点的验证码中间页：只要出现明显的验证文案，也视为登录门禁页
    if has_verification_text and is_douyin_domain:
        return PageType.LOGIN

    # 媒体/流式内容判定逻辑：
    # - 对抖音等纯内容流网站，只要包含媒体元素就视作 CONTENT_STREAM；
    # - 对其他站点，仅在“媒体明显且包含典型 feed 标记”时视作 CONTENT_STREAM，
    #   避免把知乎这类带“推荐/话题”导航的功能首页误判为纯内容流。
    if has_media and is_douyin_domain:
        return PageType.CONTENT_STREAM

    if has_media and ("data-feed" in html_lower or any(keyword in html_lower for keyword in STREAM_KEYWORDS)):
        return PageType.CONTENT_STREAM

    if any(keyword in combined_text for keyword in STATIC_KEYWORDS):
        return PageType.STATIC

    if button_count < 2:
        return PageType.STATIC

    if "third-party" in url:
        return PageType.THIRD_PARTY

    return PageType.FUNCTIONAL


__all__ = ["classify_page_type"]
