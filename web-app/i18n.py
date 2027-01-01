from __future__ import annotations

from datetime import date

from flask import abort

SUPPORTED_LANGUAGES = ("zh", "en")
DEFAULT_LANGUAGE = "zh"
LANG_COOKIE_NAME = "preferred_language"
HTML_LANG = {
    "zh": "zh-CN",
    "en": "en",
}
TRANSLATIONS = {
    "zh": {
        "language.short.zh": "中",
        "language.short.en": "EN",
        "language.zh": "中文",
        "language.en": "English",
        "nav.notes": "Notes",
        "nav.briefs": "Brief",
        "nav.about": "About",
        "nav.menu": "Menu",
        "settings.label": "设置",
        "settings.language": "语言",
        "settings.account": "账户",
        "theme.label": "外观",
        "theme.light": "浅色",
        "theme.dark": "深色",
        "theme.system": "自动",
        "auth.login": "使用通行密钥登录",
        "auth.manage": "管理通行密钥",
        "auth.logout": "退出登录",
        "auth.logout_short": "退出",
        "auth.passkeys": "通行密钥",
        "auth.command": "网站命令",
        "auth.command_hint": "可用命令：{commands}",
        "auth.sign_in_first": "请先登录",
        "auth.signed_in": "已登录",
        "auth.close": "关闭",
        "auth.retry": "重试",
        "auth.sign_in": "登录",
        "auth.add": "添加通行密钥",
        "auth.name": "通行密钥名称",
        "auth.save": "保存通行密钥",
        "auth.delete": "删除",
        "auth.cancel": "取消",
        "auth.confirm_delete": "确认删除",
        "auth.error": "操作失败，请重试。",
        "auth.cancelled": "验证未完成。",
        "auth.unavailable": "当前浏览器无法使用通行密钥。",
        "auth.working": "请按设备提示操作。",
        "auth.registration_expired": "请在服务器上生成新的注册链接。",
        "auth.enrolled": "通行密钥已保存。现在可以登录。",
        "auth.temporary": "临时会话会在登录 10 小时后过期。",
        "home.greeting.morning": "早上好",
        "home.greeting.afternoon": "下午好",
        "home.greeting.evening": "晚上好",
        "home.greeting.night": "晚安",
        "home.greeting.owner": "，hanjie。",
        "home.evening": "10 点以前，都是你的。",
        "home.closing": "挑个喜欢的，给今晚收个尾吧。",
        "home.night": "今天辛苦了。",
        "home.night.open": "展开首页",
        "home.report.fine": "一切正常。",
        "home.report.one": "{what}。",
        "home.report.many": "有 {count} 件事要看一下。",
        "home.report.memory": "内存快用完了",
        "home.report.swap": "Swap 用掉了一半以上",
        "home.report.disk": "磁盘快满了",
        "home.report.no_containers": "我暂时看不到容器的状态。",
        "home.report.no_server": "我暂时看不到服务器。",
        "home.brief.today": "今天的简报",
        "home.brief.older": "{date}的简报",
        "home.brief.late": "今天的还没送达",
        "home.brief.none": "简报",
        "home.brief.count": "{count} 条",
        "home.brief.read": "已读",
        "home.brief.open": "打开 →",
        "home.brief.ai": "技术",
        "home.brief.non_ai_hot": "圈外",
        "home.server": "服务器",
        "home.server.logs": "日志 →",
        "home.server.memory": "内存可用",
        "home.server.disk": "磁盘",
        "home.server.containers": "{count} 个容器",
        "home.server.rest": "系统及其他",
        "home.server.down": "没有在运行",
        "home.server.unhealthy": "健康检查失败",
        "home.server.restarted": "{ago}重启过",
        "home.server.no_containers": "暂时读不到容器状态",
        "home.server.stale": "暂时读不到最新数字",
        "docs.directory": "目录",
        "docs.page.title.notes": "笔记",
        "docs.section.recent": "最近更新",
        "docs.count.notes": "{count} 篇笔记",
        "docs.count.notes.one": "1 篇笔记",
        "docs.empty.no_notes": "还没有笔记。",
        "note.meta.published": "发布",
        "note.meta.updated": "更新",
        "note.toc.title": "本页目录",
        "note.image_preview.label": "图片预览",
        "note.image_preview.close": "关闭图片预览",
        "note.new": "新建笔记",
        "note.new.label": "新笔记的名字",
        "note.new.name": "笔记名",
        "note.new.path": "文件夹/笔记名",
        "note.new.go": "新建",
        "note.new.exists": "已经有这篇笔记了",
        "note.new.open": "打开它",
        "note.new.folder": "会新建文件夹 {folder}/",
        "note.new.no_folder": "前面要写文件夹，比如 tools/",
        "note.new.characters": "名字里不能有 {characters}",
        "note.new.invalid": "这个名字不能用",
        "note.new.reserved": "网站不会把它当成笔记，换一个名字",
        "note.new.too_long": "名字太长了",
        "note.delete": "删除",
        "note.delete.question": "删除「{title}」？",
        "note.delete.hint": "以后仍可以从 GitHub 的历史里找回。",
        "note.delete.working": "正在删除",
        "note.delete.done": "已删除「{title}」",
        "note.delete.error.session": "登录已过期，所以没有删除。",
        "note.delete.error.conflict": "网站显示的还不是最新版，所以没有删除。请稍后刷新再试。",
        "note.edit": "编辑",
        "note.edit.preview": "预览",
        "note.edit.back": "返回",
        "note.edit.back_hint": "回到笔记（Esc）",
        "note.edit.source": "笔记原文",
        "note.edit.save": "保存",
        "note.edit.saving": "正在保存",
        "note.edit.saved": "已保存，正在同步",
        "note.edit.synced": "已同步",
        "note.edit.slow": "已保存到 GitHub，网站还没有更新。",
        "note.edit.unsaved": "改动还没有保存。",
        "note.edit.discard": "放弃改动",
        "note.edit.keep": "继续编辑",
        "note.edit.restored": "已找回上次没保存的改动。",
        "note.edit.exists": "已经有这篇笔记了，现在是在编辑它。",
        "note.edit.copy": "复制我的改动",
        "note.edit.copied": "已复制",
        "note.edit.latest": "载入最新版",
        "note.edit.error.session": "登录已过期。改动还在这台设备上。",
        "note.edit.error.conflict": "这篇笔记在别处改过了，所以没有保存。",
        "note.edit.error.missing": "GitHub 上找不到这篇笔记，可能已经移走或删除。",
        "note.edit.error.unconfigured": "网站还没有配置 GitHub 密钥。",
        "note.edit.error.token": "GitHub 密钥不能用，可能已经过期，要在服务器上换一个。",
        "note.edit.error.busy": "GitHub 暂时没有接受，请稍后再试。",
        "note.edit.error.unreachable": "网站连不上 GitHub，请稍后再试。",
        "note.edit.error.render": "网站显示不出这样的写法，请改一改再试。",
        "note.edit.error.too_long": "笔记太长，网站收不下。",
        "note.edit.error.network": "连不上网站，请稍后再试。",
        "note.edit.search.find": "查找",
        "note.edit.search.replace_with": "替换为",
        "note.edit.search.next": "下一个",
        "note.edit.search.previous": "上一个",
        "note.edit.search.all": "全选",
        "note.edit.search.replace": "替换",
        "note.edit.search.replace_all": "全部替换",
        "note.edit.search.case": "区分大小写",
        "note.edit.search.regexp": "正则",
        "note.edit.search.word": "整词",
        "note.edit.search.close": "关闭",
        "briefs.page.title": "Daily Brief",
        "briefs.language_note": "Daily Brief 正文目前仅提供中文。",
        "briefs.empty.title": "最近 14 天暂无简报",
        "briefs.empty.description": "新的 Daily Brief 发布后会出现在这里。",
        "briefs.section.ai": "技术精选",
        "briefs.section.non_ai_hot": "圈外热门",
        "briefs.section.empty": "本栏目今天没有选中内容。",
        "briefs.details": "关于这条摘要",
        "briefs.generation.materials": "材料获取",
        "briefs.generation.sources": "摘要依据：",
        "briefs.generation.outcome": "生成情况：",
        "briefs.generation.source_separator": "、",
        "briefs.generation.last_attempt": "最后尝试：{method}",
        "briefs.generation.recovery_reason": "替代获取原因：{reason}",
        "briefs.generation.unrecorded": "未记录",
        "briefs.generation.no_sources": "无",
        "briefs.generation.model_reported": "（模型自述）",
        "briefs.generation.reasoning_effort": "reasoning effort: {effort}",
        "briefs.generation.source.webpage": "网页正文",
        "briefs.generation.source.web_metadata": "网页元信息",
        "briefs.generation.source.web_body": "网页正文",
        "briefs.generation.source.hn_post": "HN 帖子",
        "briefs.generation.source.hn_comments": "HN 评论",
        "briefs.generation.material_status.success": "已获取",
        "briefs.generation.material_status.empty": "无内容",
        "briefs.generation.material_status.failed": "获取失败",
        "briefs.generation.material_status.not_attempted": "未尝试",
        "briefs.generation.material_status.not_needed": "无需获取",
        "briefs.generation.material_status.unknown": "未记录",
        "briefs.generation.status.success": "成功",
        "briefs.generation.status.insufficient": "材料不足",
        "briefs.generation.status.failed": "生成失败",
        "briefs.generation.status.not_attempted": "未尝试",
        "briefs.generation.status.unknown": "未记录",
        "briefs.generation.reason.unknown": "原因未记录",
        "briefs.generation.reason.archive_unavailable": "未找到可用存档",
        "briefs.generation.reason.response_too_large": "原文超过获取大小上限",
        "briefs.generation.reason.challenge_page": "网站验证页面",
        "briefs.generation.reason.cloudflare_challenge": "Cloudflare 验证",
        "briefs.generation.reason.datadome_challenge": "DataDome 验证",
        "briefs.generation.reason.vercel_challenge": "Vercel 验证",
        "briefs.generation.reason.empty_content": "未取得有效内容",
        "briefs.generation.reason.network_timeout": "网络超时",
        "briefs.generation.reason.tls_issuer_unavailable": "TLS 证书颁发方不可用",
        "briefs.generation.reason.source_material_insufficient": "现有材料不足以生成摘要",
        "briefs.generation.reason.network_error": "网络请求失败",
        "briefs.generation.reason.http_error": "服务返回错误",
        "briefs.generation.reason.extraction_failed": "内容提取失败",
        "briefs.generation.reason.rate_limited": "请求受限或额度耗尽",
        "briefs.generation.reason.authentication_failed": "服务认证失败",
        "briefs.generation.reason.provider_unavailable": "模型服务暂不可用",
        "briefs.generation.reason.invalid_response": "模型返回内容不符合要求",
        "briefs.generation.reason.no_materials": "没有可用材料",
        "briefs.previous": "上一期",
        "briefs.next": "下一期",
        "briefs.back_to_top": "回到顶部",
        "briefs.days.label": "最近 14 天的简报",
        "briefs.days.missing": "{date}没有简报",
        "briefs.count.one": "1 条",
        "briefs.count": "{count} 条",
        "briefs.selection_basis": "入选依据：",
        "briefs.generation.origin.archived_copy": "原文存档",
        "briefs.generation.origin.same_article": "同一篇文章",
        "briefs.generation.origin.syndicated_copy": "同稿转载",
        "briefs.generation.origin.alternate_reporting": "同一事件的其他报道",
        "briefs.generation.method.direct": "直接请求",
        "briefs.generation.method.jina": "Jina Reader",
        "briefs.generation.method.wayback": "Wayback Machine",
        "briefs.generation.method.github_readme": "GitHub README",
        "briefs.generation.method.github_raw": "GitHub Raw",
        "briefs.generation.method.youtube_caption": "YouTube 字幕",
        "briefs.generation.method.story_text": "HN 帖子内容",
        "briefs.discussion": "HN 讨论",
        "briefs.points": "points",
        "briefs.comments": "条评论",
        "about.tagline": "上海 AI 驾驶员，做开发和云运维。",
        "about.site.lead": "这是我自己搭建的作品，她会成为我的个人中枢。",
        "about.site.home.term": "首页",
        "about.site.home.text": "是她每天跟我说话的地方：问声好，告诉我今天的简报到了没有。",
        "about.site.briefs.term": "简报",
        "about.site.briefs.text": "每天从 Hacker News 和技术新闻里挑出值得读的文章，写好摘要；我会和 AI 一条一条地读、一条一条地聊。",
        "about.site.notes.term": "笔记",
        "about.site.notes.text": "是我的外置知识库：学到的东西和踩过的坑都记在这里，靠记录和复盘，让知识慢慢产生复利。",
        "about.source": "源码",
        "about.email": "邮件",
        "error.404.title": "404 · 页面不存在",
        "error.404.heading": "这里什么都没有",
        "error.404.body": "地址可能写错了，或者这一页已经搬走。",
        "error.404.home": "回到首页 →",
    },
    "en": {
        "language.short.zh": "中",
        "language.short.en": "EN",
        "language.zh": "中文",
        "language.en": "English",
        "nav.notes": "Notes",
        "nav.briefs": "Brief",
        "nav.about": "About",
        "nav.menu": "Menu",
        "settings.label": "Settings",
        "settings.language": "Language",
        "settings.account": "Account",
        "theme.label": "Appearance",
        "theme.light": "Light",
        "theme.dark": "Dark",
        "theme.system": "Auto",
        "auth.login": "Sign in with a passkey",
        "auth.manage": "Manage passkeys",
        "auth.logout": "Sign out",
        "auth.logout_short": "Sign out",
        "auth.passkeys": "Passkeys",
        "auth.command": "Site command",
        "auth.command_hint": "Available commands: {commands}",
        "auth.sign_in_first": "Sign in first",
        "auth.signed_in": "Already signed in",
        "auth.close": "Close",
        "auth.retry": "Try again",
        "auth.sign_in": "Sign in",
        "auth.add": "Add a passkey",
        "auth.name": "Passkey name",
        "auth.save": "Save passkey",
        "auth.delete": "Remove",
        "auth.cancel": "Cancel",
        "auth.confirm_delete": "Confirm removal",
        "auth.error": "Something went wrong. Please try again.",
        "auth.cancelled": "Verification did not complete.",
        "auth.unavailable": "Passkeys are unavailable in this browser.",
        "auth.working": "Follow the prompts on your device.",
        "auth.registration_expired": "Generate a new enrollment link on the server.",
        "auth.enrolled": "Passkey saved. You can now sign in.",
        "auth.temporary": "This temporary session expires 10 hours after sign-in.",
        "home.greeting.morning": "Good morning",
        "home.greeting.afternoon": "Good afternoon",
        "home.greeting.evening": "Good evening",
        "home.greeting.night": "Good night",
        "home.greeting.owner": ", hanjie.",
        "home.evening": "Until ten, it's all yours.",
        "home.closing": "End tonight on a favorite.",
        "home.night": "You've done enough today.",
        "home.night.open": "Show the page",
        "home.report.fine": "All is well.",
        "home.report.one": "{what}.",
        "home.report.many": "{count} things need a look.",
        "home.report.memory": "Memory is running out",
        "home.report.swap": "More than half of swap is in use",
        "home.report.disk": "The disk is almost full",
        "home.report.no_containers": "I can't see the containers.",
        "home.report.no_server": "I can't see the server.",
        "home.brief.today": "Today's brief",
        "home.brief.older": "Brief of {date}",
        "home.brief.late": "today's isn't in yet",
        "home.brief.none": "Brief",
        "home.brief.count": "{count} in total",
        "home.brief.read": "read",
        "home.brief.open": "Open →",
        "home.brief.ai": "Tech",
        "home.brief.non_ai_hot": "Beyond",
        "home.server": "Server",
        "home.server.logs": "Logs →",
        "home.server.memory": "RAM free",
        "home.server.disk": "Disk",
        "home.server.containers": "{count} containers",
        "home.server.rest": "System and other",
        "home.server.down": "is not running",
        "home.server.unhealthy": "fails health check",
        "home.server.restarted": "restarted {ago}",
        "home.server.no_containers": "Container status is unavailable right now",
        "home.server.stale": "The latest numbers are unavailable right now",
        "docs.directory": "Folders",
        "docs.page.title.notes": "Notes",
        "docs.section.recent": "Recently updated",
        "docs.count.notes": "{count} notes",
        "docs.count.notes.one": "1 note",
        "docs.empty.no_notes": "No notes yet.",
        "note.meta.published": "Published",
        "note.meta.updated": "Updated",
        "note.toc.title": "On This Page",
        "note.image_preview.label": "Image preview",
        "note.image_preview.close": "Close image preview",
        "note.new": "New note",
        "note.new.label": "Name of the new note",
        "note.new.name": "name",
        "note.new.path": "folder/name",
        "note.new.go": "Create",
        "note.new.exists": "This note already exists",
        "note.new.open": "Open it",
        "note.new.folder": "Creates the folder {folder}/",
        "note.new.no_folder": "Put a folder first, such as tools/",
        "note.new.characters": "A name cannot have {characters}",
        "note.new.invalid": "This name cannot be used",
        "note.new.reserved": "The site would not take this for a note. Choose another name",
        "note.new.too_long": "This name is too long",
        "note.delete": "Delete",
        "note.delete.question": "Delete “{title}”?",
        "note.delete.hint": "You can still get it back from the history on GitHub.",
        "note.delete.working": "Deleting",
        "note.delete.done": "Deleted “{title}”",
        "note.delete.error.session": "Your session has ended, so nothing was deleted.",
        "note.delete.error.conflict": "The site does not show the latest version yet, so nothing was deleted. Reload later and try again.",
        "note.edit": "Edit",
        "note.edit.preview": "Preview",
        "note.edit.back": "Back",
        "note.edit.back_hint": "Back to the note (Esc)",
        "note.edit.source": "Note source",
        "note.edit.save": "Save",
        "note.edit.saving": "Saving",
        "note.edit.saved": "Saved, syncing",
        "note.edit.synced": "Synced",
        "note.edit.slow": "Saved to GitHub. The site has not caught up yet.",
        "note.edit.unsaved": "Your changes are not saved.",
        "note.edit.discard": "Discard changes",
        "note.edit.keep": "Keep editing",
        "note.edit.restored": "Your unsaved changes are back.",
        "note.edit.exists": "This note already exists. You are editing it now.",
        "note.edit.copy": "Copy my text",
        "note.edit.copied": "Copied",
        "note.edit.latest": "Load the latest",
        "note.edit.error.session": "Your session has ended. Your changes are still on this device.",
        "note.edit.error.conflict": "This note was changed elsewhere, so nothing was saved.",
        "note.edit.error.missing": "This note is no longer on GitHub. It may have been moved or deleted.",
        "note.edit.error.unconfigured": "The site has no GitHub token yet.",
        "note.edit.error.token": "The GitHub token does not work, perhaps because it has expired. Replace it on the server.",
        "note.edit.error.busy": "GitHub refused for now. Try again later.",
        "note.edit.error.unreachable": "The site cannot reach GitHub. Try again later.",
        "note.edit.error.render": "The site cannot show this text. Change it and try again.",
        "note.edit.error.too_long": "This note is too long for the site.",
        "note.edit.error.network": "Cannot reach the site. Try again later.",
        "note.edit.search.find": "Find",
        "note.edit.search.replace_with": "Replace",
        "note.edit.search.next": "Next",
        "note.edit.search.previous": "Previous",
        "note.edit.search.all": "All",
        "note.edit.search.replace": "Replace",
        "note.edit.search.replace_all": "Replace all",
        "note.edit.search.case": "Match case",
        "note.edit.search.regexp": "Regexp",
        "note.edit.search.word": "By word",
        "note.edit.search.close": "Close",
        "briefs.page.title": "Daily Brief",
        "briefs.language_note": "Daily Brief entries are currently published in Chinese only.",
        "briefs.empty.title": "No briefs in the last 14 days",
        "briefs.empty.description": "New Daily Brief editions will appear here when published.",
        "briefs.section.ai": "Tech picks",
        "briefs.section.non_ai_hot": "Beyond the bubble",
        "briefs.section.empty": "No items were selected for this section today.",
        "briefs.details": "About this summary",
        "briefs.generation.materials": "Material retrieval",
        "briefs.generation.sources": "Summary sources:",
        "briefs.generation.outcome": "Generation:",
        "briefs.generation.source_separator": ", ",
        "briefs.generation.last_attempt": "Last attempt: {method}",
        "briefs.generation.recovery_reason": "Recovery reason: {reason}",
        "briefs.generation.unrecorded": "Not recorded",
        "briefs.generation.no_sources": "None",
        "briefs.generation.model_reported": " (model-reported)",
        "briefs.generation.reasoning_effort": "reasoning effort: {effort}",
        "briefs.generation.source.webpage": "Webpage body",
        "briefs.generation.source.web_metadata": "Page metadata",
        "briefs.generation.source.web_body": "Webpage body",
        "briefs.generation.source.hn_post": "HN post",
        "briefs.generation.source.hn_comments": "HN comments",
        "briefs.generation.material_status.success": "Retrieved",
        "briefs.generation.material_status.empty": "No content",
        "briefs.generation.material_status.failed": "Failed",
        "briefs.generation.material_status.not_attempted": "Not attempted",
        "briefs.generation.material_status.not_needed": "Not needed",
        "briefs.generation.material_status.unknown": "Not recorded",
        "briefs.generation.status.success": "Succeeded",
        "briefs.generation.status.insufficient": "Insufficient material",
        "briefs.generation.status.failed": "Failed",
        "briefs.generation.status.not_attempted": "Not attempted",
        "briefs.generation.status.unknown": "Not recorded",
        "briefs.generation.reason.unknown": "Reason not recorded",
        "briefs.generation.reason.archive_unavailable": "No usable archive found",
        "briefs.generation.reason.response_too_large": "Source exceeds retrieval size limit",
        "briefs.generation.reason.challenge_page": "Site challenge page",
        "briefs.generation.reason.cloudflare_challenge": "Cloudflare challenge",
        "briefs.generation.reason.datadome_challenge": "DataDome challenge",
        "briefs.generation.reason.vercel_challenge": "Vercel challenge",
        "briefs.generation.reason.empty_content": "No usable content retrieved",
        "briefs.generation.reason.network_timeout": "Network timeout",
        "briefs.generation.reason.tls_issuer_unavailable": "TLS issuer unavailable",
        "briefs.generation.reason.source_material_insufficient": "Available material does not support a summary",
        "briefs.generation.reason.network_error": "Network request failed",
        "briefs.generation.reason.http_error": "Service returned an HTTP error",
        "briefs.generation.reason.extraction_failed": "Content extraction failed",
        "briefs.generation.reason.rate_limited": "Rate or quota limit reached",
        "briefs.generation.reason.authentication_failed": "Service authentication failed",
        "briefs.generation.reason.provider_unavailable": "Model service unavailable",
        "briefs.generation.reason.invalid_response": "Invalid model response",
        "briefs.generation.reason.no_materials": "No available material",
        "briefs.previous": "Previous brief",
        "briefs.next": "Next brief",
        "briefs.back_to_top": "Back to top",
        "briefs.days.label": "Briefs from the last 14 days",
        "briefs.days.missing": "No brief on {date}",
        "briefs.count.one": "1 item",
        "briefs.count": "{count} items",
        "briefs.selection_basis": "Selection basis:",
        "briefs.generation.origin.archived_copy": "archived copy of the article",
        "briefs.generation.origin.same_article": "the same article",
        "briefs.generation.origin.syndicated_copy": "a syndicated copy",
        "briefs.generation.origin.alternate_reporting": "alternate reporting on the same event",
        "briefs.generation.method.direct": "direct request",
        "briefs.generation.method.jina": "Jina Reader",
        "briefs.generation.method.wayback": "Wayback Machine",
        "briefs.generation.method.github_readme": "GitHub README",
        "briefs.generation.method.github_raw": "GitHub Raw",
        "briefs.generation.method.youtube_caption": "YouTube captions",
        "briefs.generation.method.story_text": "HN post text",
        "briefs.discussion": "HN Discussion",
        "briefs.points": "points",
        "briefs.comments": "comments",
        "about.tagline": "AI pilot in Shanghai, working on development and cloud operations.",
        "about.site.lead": "I built this site myself, and she will become my personal hub.",
        "about.site.home.term": "Home",
        "about.site.home.text": " is where she talks to me each day: a greeting, and whether today's brief has arrived.",
        "about.site.briefs.term": "Daily Brief",
        "about.site.briefs.text": " picks stories worth reading from Hacker News and tech news every day, each with a summary; I read them with AI and talk them through, one at a time.",
        "about.site.notes.term": "Notes",
        "about.site.notes.text": " is my external knowledge base: what I learn and the pitfalls I hit go here, so that, through writing things down and reviewing them, knowledge compounds over time.",
        "about.source": "Source",
        "about.email": "Email",
        "error.404.title": "404 · Page not found",
        "error.404.heading": "Nothing here",
        "error.404.body": "The address may be mistyped, or the page has moved.",
        "error.404.home": "Back home →",
    },
}


def normalize_language(value: str | None) -> str | None:
    if not value:
        return None

    normalized = value.strip().lower().replace("_", "-")
    if normalized.startswith("zh"):
        return "zh"
    if normalized.startswith("en"):
        return "en"
    return None


def get_language_from_cookie(raw_cookie: str | None) -> str | None:
    return normalize_language(raw_cookie)


def get_language_from_header(raw_header: str | None) -> str | None:
    if not raw_header:
        return None

    candidates = []
    for position, item in enumerate(raw_header.split(",")):
        token = item.strip()
        if not token:
            continue

        parts = [part.strip() for part in token.split(";") if part.strip()]
        language_tag = parts[0]
        quality = 1.0

        for part in parts[1:]:
            if part.startswith("q="):
                try:
                    quality = float(part[2:])
                except ValueError:
                    quality = 0.0
                break

        normalized = normalize_language(language_tag)
        if normalized:
            candidates.append((quality, position, normalized))

    if not candidates:
        return None

    candidates.sort(key=lambda item: (-item[0], item[1]))
    return candidates[0][2]


def resolve_preferred_language(
    cookie_value: str | None, accept_language_header: str | None
) -> str:
    cookie_language = get_language_from_cookie(cookie_value)
    if cookie_language:
        return cookie_language

    header_language = get_language_from_header(accept_language_header)
    if header_language:
        return header_language

    return DEFAULT_LANGUAGE


def html_lang_code(lang: str | None) -> str:
    normalized = normalize_language(lang) or DEFAULT_LANGUAGE
    return HTML_LANG.get(normalized, HTML_LANG[DEFAULT_LANGUAGE])


def get_language_from_path(path: str | None) -> str | None:
    if not path:
        return None

    first_segment = path.lstrip("/").split("/", 1)[0]
    if first_segment in SUPPORTED_LANGUAGES:
        return first_segment

    return None


def require_language(lang: str) -> str:
    """Return the language of a page's address, or answer 404 when it is not one."""
    if lang not in SUPPORTED_LANGUAGES:
        abort(404)
    return lang


def public_path(lang: str, suffix: str = "") -> str:
    normalized = normalize_language(lang) or DEFAULT_LANGUAGE
    suffix = suffix or ""
    if suffix and not suffix.startswith("/"):
        suffix = f"/{suffix}"
    if not suffix:
        return f"/{normalized}/"
    return f"/{normalized}{suffix}"


def alternate_language(lang: str) -> str:
    normalized = normalize_language(lang) or DEFAULT_LANGUAGE
    return "en" if normalized == "zh" else "zh"


def switch_language_path(path: str, target_lang: str) -> str:
    parts = [segment for segment in path.split("/") if segment]
    if parts and parts[0] in SUPPORTED_LANGUAGES:
        suffix = "/".join(parts[1:])
        return public_path(target_lang, suffix)
    return public_path(target_lang)


def translate(lang: str | None, key: str, fallback: str | None = None) -> str:
    normalized = normalize_language(lang) or DEFAULT_LANGUAGE
    return TRANSLATIONS.get(normalized, {}).get(
        key, fallback if fallback is not None else key
    )


ZH_WEEKDAYS = "一二三四五六日"
EN_WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
EN_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def format_day(day: date, lang: str | None, *, weekday: bool = True) -> str:
    """Return a short calendar label such as "10月6日 星期二" or "Tue, Oct 6"."""
    if normalize_language(lang) == "en":
        label = f"{EN_MONTHS[day.month - 1]} {day.day}"
        return f"{EN_WEEKDAYS[day.weekday()]}, {label}" if weekday else label
    label = f"{day.month}月{day.day}日"
    return f"{label} 星期{ZH_WEEKDAYS[day.weekday()]}" if weekday else label
