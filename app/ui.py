from __future__ import annotations
import base64
import calendar
from datetime import date
from datetime import datetime
from urllib.parse import quote

import streamlit as st

from moment_log.config import get_settings
from moment_log.internal_api import ensure_internal_api_server
from moment_log.models import CreateEntryPayload, CreateMediaPayload
from moment_log.service import MomentService
from moment_log.utils import configure_logging

try:
    import pandas as pd
except Exception:  # pragma: no cover
    pd = None


settings = get_settings()
configure_logging(settings.log_level)
service = MomentService(settings)

# 图片灯箱分组计数器，保证同一条记录中的图片视为一组
_image_group_counter = 0


def initialize_capture_state() -> None:
    defaults = {
        "capture_text": "",
        "capture_place_name": "",
        "capture_latitude": "",
        "capture_longitude": "",
        "capture_captured_at": service.default_captured_at(),
        "capture_source_device": "web",
        "capture_location_notice": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def initialize_browser_state() -> None:
    defaults = {
        "sidebar_page": "快速记录",
        "page_request": "",
        "detail_entry_id": "",
        "detail_return_page": "搜索回看",
        "trash_feedback": "",
        "trash_page": 1,
        "map_selected_place": "",
        "map_last_selected_place": "",
        "map_place_page": 1,
        "map_places_list_page": 1,
        "map_place_search": "",
        "map_last_place_search": "",
        "map_feedback": "",
        "review_feedback": "",
        "review_page": 1,
        "review_last_signature": "",
        "timeline_selected_month": "",
        "timeline_last_selected_month": "",
        "timeline_selected_day": "",
        "timeline_last_selected_day": "",
        "timeline_entry_page": 1,
        "timeline_feedback": "",
        "edit_entry_id": "",
        "edit_feedback": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def inject_styles() -> None:
    st.markdown(
        """
        <style>
        :root { color-scheme: light; }
        .stApp { background: linear-gradient(180deg, #f4efe8 0%, #fcfaf7 24%, #ffffff 100%); color: #18212f; }
        .block-container { max-width: 1180px; padding-top: 1.5rem; padding-bottom: 3rem; }
        [data-testid="stSidebar"] { background: #f6f0e7; border-right: 1px solid #e7ddcf; }
        .hero {
            padding: 1.4rem 1.5rem;
            border-radius: 18px;
            background: linear-gradient(135deg, #fff7ed 0%, #fffaf5 52%, #f0f9ff 100%);
            border: 1px solid #ead9c4;
            box-shadow: 0 16px 30px rgba(24, 33, 47, 0.06);
            margin-bottom: 1rem;
        }
        .hero h1 { margin: 0 0 .4rem 0; font-size: 2.2rem; }
        .hero p { margin: 0; color: #4b5563; line-height: 1.7; }
        .card {
            background: rgba(255, 255, 255, 0.88);
            border: 1px solid #ece2d4;
            border-radius: 16px;
            padding: 1rem 1.05rem;
            box-shadow: 0 12px 24px rgba(24, 33, 47, 0.05);
            margin-bottom: .9rem;
        }
        /* 隐藏 Streamlit 原生 UI 干扰元素（保留 header 确保侧边栏控制可用） */
        #MainMenu, footer,
        [data-testid="stToolbar"],
        [data-testid="stStatusWidget"],
        [data-testid="manage-app-button"],
        [title="Deploy"],
        [title="View app settings"],
        [title="Settings"] {
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
        }
        /* header 透明化——保留功能，隐藏视觉 */
        header, [data-testid="stHeader"] {
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
        }
        /* 隐藏 Streamlit 原生侧边栏折叠箭头 */
        [data-testid="stSidebarCollapseButton"],
        [data-testid="collapsedControl"] {
            display: none !important;
        }
        /* 强制展开侧边栏（桌面端用于恢复，移动端用于覆盖层） */
        html.sidebar-force-open [data-testid="stSidebar"] {
            display: flex !important;
            visibility: visible !important;
            opacity: 1 !important;
            transform: none !important;
            width: 300px !important;
            min-width: 300px !important;
            max-width: 600px !important;
            position: relative !important;
            z-index: 1 !important;
            overflow: visible !important;
        }
        /* 浮动切换按钮 */
        #st-sidebar-toggle-btn {
            all: unset;
            position: fixed;
            top: 6px;
            left: 6px;
            z-index: 999999;
            width: 34px;
            height: 34px;
            display: flex;
            align-items: center;
            justify-content: center;
            background: rgba(24, 33, 47, 0.65);
            color: #fff;
            border-radius: 8px;
            font-size: 17px;
            cursor: pointer;
            backdrop-filter: blur(4px);
            -webkit-backdrop-filter: blur(4px);
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            transition: background 0.15s, transform 0.15s;
            line-height: 1;
        }
        #st-sidebar-toggle-btn:hover {
            background: rgba(24, 33, 47, 0.9);
            transform: scale(1.08);
        }
        /* 移动端：默认隐藏侧边栏，通过按钮以覆盖层方式打开 */
        @media (max-width: 640px) {
            [data-testid="stSidebar"] {
                display: none !important;
            }
            html.sidebar-force-open [data-testid="stSidebar"] {
                display: flex !important;
                position: fixed !important;
                top: 0 !important;
                left: 0 !important;
                z-index: 999999 !important;
                width: 85vw !important;
                max-width: 320px !important;
                min-width: unset !important;
                height: 100vh !important;
                box-shadow: 4px 0 24px rgba(0,0,0,0.25) !important;
            }
            /* 移动端遮罩层 */
            html.sidebar-force-open::after {
                content: "";
                position: fixed;
                inset: 0;
                background: rgba(0,0,0,0.38);
                z-index: 999998;
                pointer-events: auto;
            }
            #st-sidebar-toggle-btn {
                width: 38px;
                height: 38px;
                font-size: 19px;
                top: 8px;
                left: 8px;
                border-radius: 10px;
            }
        }
        .geo-inline-button {
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 100%;
            border: 1px solid #d6c4aa;
            background: #fff7ed;
            color: #7c2d12;
            font-weight: 700;
            border-radius: 12px;
            padding: 0.72rem 1rem;
            cursor: pointer;
            font-size: 0.96rem;
        }
        .geo-inline-button:hover { background: #ffedd5; }
        .meta {
            color: #6b7280;
            font-size: .9rem;
            margin-bottom: .55rem;
        }
        .title-mini {
            color: #18212f;
            font-weight: 750;
            margin-bottom: .35rem;
        }
        .chip-row {
            display: flex;
            flex-wrap: wrap;
            gap: .5rem;
            margin: .3rem 0 .7rem 0;
        }
        .chip {
            background: #f8efe2;
            border: 1px solid #ead9c4;
            color: #7c2d12;
            border-radius: 999px;
            padding: .28rem .7rem;
            font-size: .85rem;
            font-weight: 600;
        }
        .calendar-shell {
            background: linear-gradient(180deg, rgba(255,255,255,0.95) 0%, rgba(255,248,240,0.9) 100%);
            border: 1px solid #ead9c4;
            border-radius: 22px;
            padding: 1.05rem;
            box-shadow: 0 18px 32px rgba(24, 33, 47, 0.07);
            margin-bottom: 1rem;
        }
        .calendar-toolbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            margin-bottom: .45rem;
            flex-wrap: wrap;
        }
        .calendar-title {
            font-size: 1.45rem;
            font-weight: 800;
            color: #18212f;
            letter-spacing: .02em;
        }
        .calendar-subtitle {
            color: #6b7280;
            font-size: .9rem;
            margin-top: .15rem;
        }
        .calendar-head {
            display: grid;
            grid-template-columns: repeat(7, minmax(0, 1fr));
            gap: .35rem;
            margin-bottom: .35rem;
        }
        .calendar-head div {
            text-align: center;
            color: #7b7280;
            font-size: .78rem;
            font-weight: 700;
            letter-spacing: .06em;
        }
        .calendar-hint {
            color: #6b7280;
            font-size: .86rem;
            margin: .15rem 0 .65rem 0;
        }
        .calendar-date {
            font-size: 1rem;
            font-weight: 800;
            color: #18212f;
            line-height: 1;
            margin-bottom: .32rem;
        }
        .calendar-date-muted {
            color: #b1a8a0;
        }
        .calendar-badge {
            display: inline-block;
            background: #fff3e3;
            color: #9a3412;
            border: 1px solid #f5d4b3;
            border-radius: 999px;
            padding: .12rem .4rem;
            font-size: .72rem;
            font-weight: 800;
            margin-bottom: .35rem;
        }
        .calendar-badge-selected {
            background: #18212f;
            color: #fffaf5;
            border-color: #18212f;
        }
        .calendar-empty {
            color: #c3b8ad;
            font-size: .74rem;
            min-height: 1rem;
        }
        @media (max-width: 900px) {
            .block-container { padding-top: 1rem; padding-bottom: 2rem; }
            .hero { padding: 1rem 1rem; border-radius: 16px; }
            .hero h1 { font-size: 1.65rem; }
            .hero p { font-size: .95rem; line-height: 1.55; }
            .card { padding: .85rem .85rem; }
            .calendar-shell { padding: .85rem; border-radius: 18px; }
            .calendar-title { font-size: 1.18rem; }
            .calendar-subtitle { font-size: .82rem; }
            .calendar-head { gap: .2rem; }
            .calendar-head div { font-size: .72rem; }
            .calendar-date { font-size: .9rem; }
            .calendar-badge { font-size: .66rem; padding: .1rem .32rem; }
            .calendar-empty { font-size: .68rem; }
        }
        @media (max-width: 640px) {
            .block-container { padding-left: .8rem; padding-right: .8rem; }
            .hero h1 { font-size: 1.45rem; }
            .chip-row { gap: .35rem; }
            .chip { font-size: .76rem; padding: .22rem .55rem; }
            .calendar-shell { padding: .72rem; }
            .calendar-toolbar { gap: .55rem; }
            .calendar-title { font-size: 1.06rem; }
            .calendar-subtitle { font-size: .76rem; }
            .calendar-head div { font-size: .66rem; }
            .calendar-date { font-size: .82rem; margin-bottom: .22rem; }
            .calendar-badge { font-size: .6rem; margin-bottom: .24rem; }
            iframe { height: 240px !important; }
        }
        /* 图片缩略图灯箱 */
        .entry-thumb { width:150px; height:auto; cursor:pointer; border-radius:8px; margin:4px; transition: transform 0.15s; }
        .entry-thumb:hover { transform: scale(1.05); }
        #lb-overlay { display:none; position:fixed; top:0; left:0; width:100%; height:100%; background:rgba(0,0,0,0.88); z-index:999999; cursor:pointer; }
        #lb-overlay img { max-width:90vw; max-height:90vh; object-fit:contain; border-radius:8px; position:absolute; top:50%; left:50%; transform:translate(-50%,-50%); }
        .lb-arrow {
            all: unset;
            position: fixed;
            top: 50%;
            transform: translateY(-50%);
            z-index: 10000000;
            color: rgba(255,255,255,0.7);
            font-size: 48px;
            font-weight: 700;
            cursor: pointer;
            padding: 20px 16px;
            user-select: none;
            transition: color 0.15s, background 0.15s;
            border-radius: 8px;
            line-height: 1;
        }
        .lb-arrow:hover { color: #fff; background: rgba(255,255,255,0.12); }
        .lb-arrow-left { left: 8px; }
        .lb-arrow-right { right: 8px; }
        @media (max-width: 640px) {
            .lb-arrow { font-size: 36px; padding: 14px 10px; }
            .lb-arrow-left { left: 2px; }
            .lb-arrow-right { right: 2px; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def inject_date_picker_chinese() -> None:
    """注入 JS 将 Streamlit 日期选择器的英文翻译为中文。"""
    st.html(
        """
        <script>
        (function() {
            const MONTHS = {
                'January': '一月', 'February': '二月', 'March': '三月', 'April': '四月',
                'May': '五月', 'June': '六月', 'July': '七月', 'August': '八月',
                'September': '九月', 'October': '十月', 'November': '十一月', 'December': '十二月'
            };
            const DAYS = {
                'Su': '日', 'Mo': '一', 'Tu': '二', 'We': '三', 'Th': '四', 'Fr': '五', 'Sa': '六'
            };

            function translate(node) {
                const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
                const textNodes = [];
                while (walker.nextNode()) textNodes.push(walker.currentNode);
                textNodes.forEach(function(n) {
                    var t = n.textContent;
                    if (!t || !t.trim()) return;
                    var changed = false;
                    for (var en in MONTHS) {
                        if (t.indexOf(en) !== -1) {
                            t = t.replace(new RegExp('\\\\b' + en + '\\\\b', 'g'), MONTHS[en]);
                            changed = true;
                        }
                    }
                    for (var en in DAYS) {
                        if (t.trim() === en) {
                            t = DAYS[en];
                            changed = true;
                            break;
                        }
                    }
                    if (t === 'Today') { t = '今天'; changed = true; }
                    if (changed) n.textContent = t;
                });
            }

            document.addEventListener('click', function() {
                setTimeout(function() {
                    var popups = document.querySelectorAll('[data-baseweb="popover"]');
                    popups.forEach(translate);
                }, 50);
            });

            new MutationObserver(function(mutations) {
                mutations.forEach(function(m) {
                    m.addedNodes.forEach(function(node) {
                        if (node.nodeType === 1) {
                            setTimeout(function() { translate(node); }, 30);
                        }
                    });
                });
            }).observe(document.body, {childList: true, subtree: true});
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def inject_lightbox() -> None:
    """注入图片点击放大灯箱 JS，支持多张图片左右箭头切换。"""
    st.html(
        """
        <script>
        (function() {
            if (window._lb) return;
            window._lb = true;
            var overlay = document.createElement('div');
            overlay.id = 'lb-overlay';
            var img = document.createElement('img');
            overlay.appendChild(img);

            var prevBtn = document.createElement('button');
            prevBtn.className = 'lb-arrow lb-arrow-left';
            prevBtn.innerHTML = '&#10094;';
            prevBtn.style.display = 'none';
            overlay.appendChild(prevBtn);

            var nextBtn = document.createElement('button');
            nextBtn.className = 'lb-arrow lb-arrow-right';
            nextBtn.innerHTML = '&#10095;';
            nextBtn.style.display = 'none';
            overlay.appendChild(nextBtn);

            document.body.appendChild(overlay);

            var currentGallery = [];
            var currentIndex = 0;

            function showImage(index) {
                currentIndex = index;
                img.src = currentGallery[index].src;
                prevBtn.style.display = index > 0 ? 'block' : 'none';
                nextBtn.style.display = index < currentGallery.length - 1 ? 'block' : 'none';
            }

            overlay.addEventListener('click', function(e) {
                if (e.target === overlay) {
                    overlay.style.display = 'none';
                    currentGallery = [];
                }
            });

            prevBtn.addEventListener('click', function(e) {
                e.stopPropagation();
                if (currentIndex > 0) showImage(currentIndex - 1);
            });

            nextBtn.addEventListener('click', function(e) {
                e.stopPropagation();
                if (currentIndex < currentGallery.length - 1) showImage(currentIndex + 1);
            });

            document.addEventListener('keydown', function(e) {
                if (overlay.style.display !== 'flex') return;
                if (e.key === 'Escape') {
                    overlay.style.display = 'none';
                    currentGallery = [];
                }
                if (e.key === 'ArrowLeft' && currentIndex > 0) showImage(currentIndex - 1);
                if (e.key === 'ArrowRight' && currentIndex < currentGallery.length - 1) showImage(currentIndex + 1);
            });

            document.addEventListener('click', function(e) {
                if (e.target.classList.contains('entry-thumb')) {
                    var group = e.target.dataset.group;
                    currentGallery = Array.from(document.querySelectorAll('.entry-thumb[data-group="' + group + '"]'));
                    currentIndex = parseInt(e.target.dataset.index) || 0;
                    showImage(currentIndex);
                    overlay.style.display = 'flex';
                }
            });
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def render_entry_card(entry, *, actions_prefix: str = "", allow_delete: bool = False, show_detail: bool = True) -> None:
    with st.container(border=True):
        st.markdown(f"**{entry.text}**")
        place = entry.place_name or "未填写地点"
        st.markdown(
            f'<div class="meta">时间: {format_display_datetime(entry.captured_at)} | 地点: {place} | 媒体: {len(entry.media_items)} | 来源: {entry.source_device}</div>',
            unsafe_allow_html=True,
        )
        deleted_chip = "<span class='chip'>已删除</span>" if entry.deleted_at else ""
        st.markdown(
            "<div class='chip-row'>"
            f"<span class='chip'>{entry.source_device}</span>"
            f"<span class='chip'>{'有媒体' if entry.media_items else '纯文字'}</span>"
            f"{deleted_chip}"
            "</div>",
            unsafe_allow_html=True,
        )
        images = [media for media in entry.media_items if media.media_type == "image"]
        videos = [media for media in entry.media_items if media.media_type == "video"]
        if images:
            global _image_group_counter
            group_id = _image_group_counter
            _image_group_counter += 1
            parts: list[str] = []
            for i, media in enumerate(images):
                try:
                    with open(media.storage_path, "rb") as fh:
                        b64 = base64.b64encode(fh.read()).decode()
                    mime = media.mime_type or "image/jpeg"
                    parts.append(
                        f'<img src="data:{mime};base64,{b64}" class="entry-thumb" '
                        f'data-index="{i}" data-group="{group_id}" '
                        f'title="{quote(media.file_name)}" loading="lazy" />'
                    )
                except OSError:
                    parts.append(
                        f'<span style="color:#999;font-size:12px;">[图片已丢失: {quote(media.file_name)}]</span>'
                    )
            st.markdown(" ".join(parts), unsafe_allow_html=True)
        for media in videos:
            with st.expander(f"视频: {media.file_name}", expanded=False):
                st.video(media.storage_path)
        if entry.latitude is not None and entry.longitude is not None:
            st.caption(f"坐标: {entry.latitude:.5f}, {entry.longitude:.5f}")
        action_cols = st.columns([1, 1, 1, 2])
        if show_detail and action_cols[0].button("查看详情", key=f"{actions_prefix}_detail_{entry.entry_id}", use_container_width=True):
            open_detail(entry.entry_id)
            st.rerun()
        if action_cols[1].button("编辑", key=f"{actions_prefix}_edit_{entry.entry_id}", use_container_width=True):
            st.session_state["edit_entry_id"] = entry.entry_id
            st.session_state["edit_feedback"] = ""
            st.session_state["page_request"] = "编辑记录"
            st.rerun()
        delete_col = action_cols[2] if show_detail else action_cols[0]
        if allow_delete and entry.deleted_at is None:
            if delete_col.button("移到回收站", key=f"{actions_prefix}_delete_{entry.entry_id}", use_container_width=True):
                deleted = service.delete_entry(entry.entry_id)
                if deleted:
                    message = f"已移入回收站: {entry.entry_id}"
                    st.session_state["map_feedback"] = message
                    st.session_state["review_feedback"] = message
                    st.session_state["timeline_feedback"] = message
                    st.session_state["trash_feedback"] = message
                    st.rerun()
                st.error("记录不存在或删除失败")


def parse_coordinates(latitude_raw: str, longitude_raw: str) -> tuple[float | None, float | None]:
    latitude = float(latitude_raw) if latitude_raw.strip() else None
    longitude = float(longitude_raw) if longitude_raw.strip() else None
    return latitude, longitude


def format_display_datetime(raw: str) -> str:
    try:
        normalized = raw.replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
    except ValueError:
        return raw
    return dt.strftime("%Y-%m-%d %H:%M")


def render_location_map(latitude: float, longitude: float, place_name: str) -> None:
    # 浏览器定位为 WGS-84，高德使用 GCJ-02，需转换后再传参，否则会偏移数百米。
    from moment_log.utils import wgs84_to_gcj02

    gcj_lng, gcj_lat = wgs84_to_gcj02(longitude, latitude)
    embed_url = f"https://uri.amap.com/marker?position={gcj_lng},{gcj_lat}&name={quote(place_name)}"
    st.markdown(
        f"""
        <div class="card" style="padding:.55rem;">
          <iframe
            src="{embed_url}"
            style="width:100%;height:320px;border:0;border-radius:12px;"
            loading="lazy"
            referrerpolicy="no-referrer-when-downgrade"
            title="{quote(place_name)}"
          ></iframe>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(f"[在高德地图中查看]({embed_url})")


def open_detail(entry_id: str) -> None:
    st.session_state["detail_entry_id"] = entry_id
    st.session_state["detail_return_page"] = st.session_state.get("sidebar_page", "搜索回看")
    st.session_state["page_request"] = "记录详情"


def set_timeline_month(month: str) -> None:
    st.session_state["timeline_selected_month"] = month
    st.session_state["timeline_last_selected_month"] = month
    st.session_state["timeline_selected_day"] = ""
    st.session_state["timeline_last_selected_day"] = ""
    st.session_state["timeline_entry_page"] = 1


def month_label(month_value: str) -> str:
    year, month = month_value.split("-")
    return f"{int(month)} 月"


def edit_page() -> None:
    initialize_browser_state()
    st.markdown("### 编辑记录")
    entry_id = st.session_state.get("edit_entry_id", "")
    if not entry_id:
        st.info("还没有选中任何记录。")
        if st.button("返回"):
            st.session_state["page_request"] = st.session_state.get("detail_return_page", "搜索回看")
            st.rerun()
        return
    entry = service.store.get_entry(entry_id)
    if not entry:
        st.warning("这条记录不存在，可能已被删除。")
        return
    if st.session_state["edit_feedback"]:
        st.success(st.session_state["edit_feedback"])
        st.session_state["edit_feedback"] = ""

    sorted_media = sorted(entry.media_items, key=lambda m: getattr(m, 'position', 0))

    # ── 已有媒体管理（表单外） ──
    if sorted_media:
        st.markdown("#### 已有媒体")
        for i, media in enumerate(sorted_media):
            cols = st.columns([1, 4, 0.6, 0.6, 0.8])
            with cols[0]:
                if media.media_type == "image":
                    try:
                        with open(media.storage_path, "rb") as fh:
                            b64 = base64.b64encode(fh.read()).decode()
                        mime = media.mime_type or "image/jpeg"
                        st.markdown(
                            f'<img src="data:{mime};base64,{b64}" '
                            f'style="width:80px;height:auto;border-radius:6px;" />',
                            unsafe_allow_html=True,
                        )
                    except OSError:
                        st.caption("文件丢失")
                else:
                    st.caption("视频")
            with cols[1]:
                st.caption(media.file_name)
            with cols[2]:
                if i > 0:
                    if st.button("←", key=f"edit_media_left_{media.media_id}", help="左移"):
                        service.move_media(entry_id, media.media_id, "left")
                        st.rerun()
            with cols[3]:
                if i < len(sorted_media) - 1:
                    if st.button("→", key=f"edit_media_right_{media.media_id}", help="右移"):
                        service.move_media(entry_id, media.media_id, "right")
                        st.rerun()
            with cols[4]:
                if st.button("删除", key=f"edit_media_del_{media.media_id}"):
                    service.remove_media(media.media_id)
                    st.rerun()

    # ── 添加新文件（表单外） ──
    with st.expander("添加图片或视频", expanded=not sorted_media):
        new_uploads = st.file_uploader(
            "选择文件",
            accept_multiple_files=True,
            type=["png", "jpg", "jpeg", "webp", "gif", "mp4", "mov", "m4v", "avi", "mkv", "webm"],
            key="edit_new_uploads",
        )
        if st.button("添加以上文件", key="edit_add_media_btn") and new_uploads:
            added = 0
            for upload in new_uploads:
                try:
                    service.add_media_to_entry(
                        entry_id,
                        CreateMediaPayload(
                            file_name=upload.name,
                            content=upload.getvalue(),
                            mime_type=upload.type or None,
                        ),
                    )
                    added += 1
                except ValueError:
                    pass
            if added:
                st.session_state["edit_feedback"] = f"已添加 {added} 个文件"
                st.rerun()

    st.divider()

    # ── 文本表单 ──
    with st.form("edit_entry_form"):
        new_text = st.text_area("内容", value=entry.text, height=100, placeholder="这一刻发生了什么")
        left, right = st.columns(2)
        with left:
            new_place = st.text_input("地点名称", value=entry.place_name or "", placeholder="例如：上海 静安寺")
            new_lat = st.text_input("纬度", value=f"{entry.latitude:.6f}" if entry.latitude is not None else "", placeholder="例如：31.223121")
        with right:
            new_captured_at = st.text_input("记录时间", value=format_display_datetime(entry.captured_at))
            new_lon = st.text_input("经度", value=f"{entry.longitude:.6f}" if entry.longitude is not None else "", placeholder="例如：121.445144")
        new_source_device = st.selectbox(
            "来源设备",
            ["web", "iphone", "android", "mac", "cli"],
            index=["web", "iphone", "android", "mac", "cli"].index(entry.source_device) if entry.source_device in ["web", "iphone", "android", "mac", "cli"] else 0,
        )
        col1, col2 = st.columns(2)
        submitted = col1.form_submit_button("保存修改", type="primary", use_container_width=True)
        cancelled = col2.form_submit_button("取消", use_container_width=True)

    if cancelled:
        st.session_state["edit_entry_id"] = ""
        st.session_state["page_request"] = "记录详情"
        st.session_state["detail_entry_id"] = entry_id
        st.rerun()

    if submitted:
        try:
            lat_val, lon_val = parse_coordinates(new_lat, new_lon)
            updated = service.update_entry(
                entry_id=entry_id,
                text=new_text,
                place_name=new_place.strip() or None,
                latitude=lat_val,
                longitude=lon_val,
                captured_at=new_captured_at.strip() or service.default_captured_at(),
                source_device=new_source_device,
            )
        except ValueError as exc:
            st.error(str(exc))
        else:
            if updated:
                st.session_state["edit_feedback"] = f"已更新: {entry_id}"
                st.session_state["detail_entry_id"] = entry_id
                st.session_state["page_request"] = "记录详情"
                st.rerun()
            else:
                st.error("更新失败，记录不存在或已被删除。")


def detail_page() -> None:
    initialize_browser_state()
    st.markdown("### 记录详情")
    entry_id = st.session_state.get("detail_entry_id", "")
    if not entry_id:
        st.info("还没有选中任何记录。")
        return
    entry = service.store.get_entry(entry_id)
    if not entry:
        st.warning("这条记录不存在，可能已经被彻底删除。")
        return
    deleted_mode = "deleted" if entry.deleted_at else "active"
    newer_id, older_id = service.store.adjacent_entry_ids(entry.entry_id, deleted_mode=deleted_mode)
    top_cols = st.columns([1, 1, 1, 1, 4])
    if top_cols[0].button("返回", use_container_width=True):
        st.session_state["page_request"] = st.session_state.get("detail_return_page", "搜索回看")
        st.rerun()
    if top_cols[1].button("上一条", disabled=not newer_id, use_container_width=True):
        if newer_id:
            open_detail(newer_id)
            st.rerun()
    if top_cols[2].button("下一条", disabled=not older_id, use_container_width=True):
        if older_id:
            open_detail(older_id)
            st.rerun()
    if entry.deleted_at is None:
        if top_cols[3].button("移到回收站", use_container_width=True):
            if service.delete_entry(entry.entry_id):
                st.session_state["trash_feedback"] = f"已移入回收站: {entry.entry_id}"
                st.session_state["page_request"] = "回收站"
                st.rerun()
        if top_cols[4].button("编辑", key="detail_edit_btn", use_container_width=True):
            st.session_state["edit_entry_id"] = entry.entry_id
            st.session_state["edit_feedback"] = ""
            st.session_state["page_request"] = "编辑记录"
            st.rerun()
    else:
        if top_cols[3].button("恢复记录", use_container_width=True):
            if service.restore_entry(entry.entry_id):
                st.session_state["trash_feedback"] = f"已恢复记录: {entry.entry_id}"
                st.rerun()
    render_entry_card(entry, actions_prefix="detail", allow_delete=False, show_detail=False)
    if entry.latitude is not None and entry.longitude is not None:
        render_location_map(entry.latitude, entry.longitude, entry.place_name or "未命名地点")


def recycle_bin_page() -> None:
    initialize_browser_state()
    st.markdown("### 回收站")
    if st.session_state["trash_feedback"]:
        st.success(st.session_state["trash_feedback"])
        st.session_state["trash_feedback"] = ""
    page_size = 20
    total_entries = service.store.count_entries(deleted_mode="deleted")
    if total_entries == 0:
        st.info("回收站还是空的。")
        return
    total_pages = max(1, (total_entries + page_size - 1) // page_size)
    st.session_state["trash_page"] = min(st.session_state["trash_page"], total_pages)
    pager_cols = st.columns([1, 2, 1])
    if pager_cols[0].button("上一页", key="trash_prev_page", disabled=st.session_state["trash_page"] <= 1):
        st.session_state["trash_page"] -= 1
        st.rerun()
    pager_cols[1].markdown(
        f"<div class='meta' style='text-align:center;'>第 {st.session_state['trash_page']} / {total_pages} 页，共 {total_entries} 条</div>",
        unsafe_allow_html=True,
    )
    if pager_cols[2].button("下一页", key="trash_next_page", disabled=st.session_state["trash_page"] >= total_pages):
        st.session_state["trash_page"] += 1
        st.rerun()
    offset = (st.session_state["trash_page"] - 1) * page_size
    entries = service.store.list_entries(limit=page_size, offset=offset, deleted_mode="deleted")
    for entry in entries:
        with st.container(border=True):
            st.markdown(f"**{entry.text}**")
            st.markdown(
                f'<div class="meta">删除时间: {format_display_datetime(entry.deleted_at or "")} | 原记录时间: {format_display_datetime(entry.captured_at)} | 地点: {entry.place_name or "未填写地点"}</div>',
                unsafe_allow_html=True,
            )
            cols = st.columns([1, 1, 1, 3])
            if cols[0].button("查看详情", key=f"trash_detail_{entry.entry_id}", use_container_width=True):
                open_detail(entry.entry_id)
                st.rerun()
            if cols[1].button("恢复", key=f"trash_restore_{entry.entry_id}", use_container_width=True):
                if service.restore_entry(entry.entry_id):
                    st.session_state["trash_feedback"] = f"已恢复记录: {entry.entry_id}"
                    st.rerun()
            if cols[2].button("彻底删除", key=f"trash_purge_{entry.entry_id}", use_container_width=True):
                if service.purge_entry(entry.entry_id):
                    st.session_state["trash_feedback"] = f"已彻底删除: {entry.entry_id}"
                    st.rerun()
                st.error("彻底删除失败")


def geolocation_button() -> None:
    html = """
        <div id="geo-inline-root">
          <button id="geo-inline-button" class="geo-inline-button" type="button">自动获取当前位置</button>
        </div>
        <script>
        (() => {
          const root = document.getElementById("geo-inline-root");
          if (!root) return;
          const button = document.getElementById("geo-inline-button");
          if (!button || button.dataset.bound === "1") return;
          button.dataset.bound = "1";
          const status = document.getElementById("geo-inline-status");

          const setInputValue = (label, value) => {
            const input = window.parent.document.querySelector(`input[aria-label="${label}"]`);
            if (!input) return false;
            const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
            input.focus();
            setter.call(input, value);
            input.dispatchEvent(new Event("input", { bubbles: true }));
            input.dispatchEvent(new Event("change", { bubbles: true }));
            input.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: "Enter", code: "Enter" }));
            input.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: "Enter", code: "Enter" }));
            input.blur();
            return true;
          };
          const setStatus = (message) => {
            if (status) status.textContent = message || "";
          };

          button.addEventListener("click", () => {
            if (!navigator.geolocation) {
              setStatus("当前浏览器不支持定位，可手动填写");
              return;
            }
            button.disabled = true;
            button.textContent = "正在获取当前位置…";
            setStatus("正在获取当前位置…");
            navigator.geolocation.getCurrentPosition(
              async (position) => {
                const latitude = position.coords.latitude;
                const longitude = position.coords.longitude;
                setInputValue("纬度", latitude.toFixed(6));
                setInputValue("经度", longitude.toFixed(6));
                try {
                  const apiBase = window.location.protocol === 'https:'
                    ? `${window.location.protocol}//${window.location.hostname}:${window.location.port}/api`
                    : `${window.location.protocol}//${window.location.hostname}:__API_PORT__`;
                  const response = await fetch(`${apiBase}/reverse-geocode?lng=${longitude}&lat=${latitude}`);
                  const payload = await response.json();
                  if (payload && payload.place_name) {
                    setInputValue("地点名称", payload.place_name);
                  }
                  setStatus((payload && payload.message) || "地点名称自动解析失败，可手动填写");
                } catch (error) {
                  setStatus("地点名称自动解析失败，可手动填写");
                } finally {
                  button.disabled = false;
                  button.textContent = "自动获取当前位置";
                }
              },
              (error) => {
                const errorMessages = {
                  1: "你已拒绝定位权限，可手动填写",
                  2: "无法获取当前位置，可手动填写",
                  3: "定位超时，可手动填写"
                };
                setStatus(errorMessages[error.code] || "自动获取当前位置失败，可手动填写");
                button.disabled = false;
                button.textContent = "自动获取当前位置";
              },
              { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
            );
          });
        })();
        </script>
        <div id="geo-inline-status" class="meta" style="margin-top:.5rem;"></div>
        """.replace("__API_PORT__", str(settings.internal_api_port))
    st.html(html, unsafe_allow_javascript=True)


def sidebar_toggle_button() -> None:
    """侧边栏浮动切换按钮——桌面端一键恢复侧边栏，移动端切换覆盖层。"""
    st.html(
        """
        <script>
        (() => {
            const doc = window.parent.document;
            if (doc.getElementById('st-sidebar-toggle-btn')) return;
            const btn = doc.createElement('button');
            btn.id = 'st-sidebar-toggle-btn';
            btn.textContent = '\u2630';
            btn.setAttribute('aria-label', '切换侧边栏');
            doc.body.appendChild(btn);

            function isMobile() { return window.innerWidth <= 640; }

            btn.addEventListener('click', function(e) {
                e.stopPropagation();
                const html = doc.documentElement;
                html.classList.toggle('sidebar-force-open');
            });

            // 移动端：点击遮罩区域关闭侧边栏
            doc.addEventListener('click', function(e) {
                if (!isMobile()) return;
                const html = doc.documentElement;
                if (!html.classList.contains('sidebar-force-open')) return;
                const sidebar = doc.querySelector('[data-testid="stSidebar"]');
                if (!sidebar) return;
                if (sidebar.contains(e.target) || e.target === btn) return;
                html.classList.remove('sidebar-force-open');
            });

            // 窗口变大时自动清理移动端状态
            window.addEventListener('resize', function() {
                if (!isMobile()) {
                    doc.documentElement.classList.remove('sidebar-force-open');
                }
            });
        })();
        </script>
        """,
        unsafe_allow_javascript=True,
    )


def capture_page() -> None:
    initialize_capture_state()
    ensure_internal_api_server(settings)
    geolocation_button()
    if st.session_state["capture_location_notice"]:
        st.info(st.session_state["capture_location_notice"])

    st.markdown(
        """
        <div class="hero">
          <h1>随手记录</h1>
          <p>一句话、几张图、一个视频，先记下来。时间自动记录；地点可直接填地点名，也可以补经纬度，后续统一搜索和回看。</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    text = st.text_area(
        "这一刻发生了什么",
        height=120,
        placeholder="例如：在静安寺附近吃到一家不错的面馆。",
        key="capture_text",
    )
    left, right = st.columns(2)
    with left:
        place_name = st.text_input(
            "地点名称",
            placeholder="例如：上海 静安寺",
            key="capture_place_name",
        )
        latitude_raw = st.text_input("纬度", placeholder="例如：31.223121", key="capture_latitude")
    with right:
        captured_at = st.text_input("记录时间", key="capture_captured_at")
        longitude_raw = st.text_input("经度", placeholder="例如：121.445144", key="capture_longitude")
    uploads = st.file_uploader(
        "上传图片或视频",
        accept_multiple_files=True,
        type=["png", "jpg", "jpeg", "webp", "gif", "mp4", "mov", "m4v", "avi", "mkv", "webm"],
    )
    source_device = st.selectbox(
        "来源设备",
        ["web", "iphone", "android", "mac", "cli"],
        key="capture_source_device",
    )
    submitted = st.button("保存这条记录", type="primary", use_container_width=True)
    if submitted:
        try:
            latitude, longitude = parse_coordinates(latitude_raw, longitude_raw)
            media_items = [
                CreateMediaPayload(file_name=upload.name, content=upload.getvalue(), mime_type=upload.type or None)
                for upload in (uploads or [])
            ]
            payload = CreateEntryPayload(
                text=text,
                captured_at=captured_at.strip() or service.default_captured_at(),
                timezone=service.local_timezone_name(),
                place_name=place_name.strip() or None,
                latitude=latitude,
                longitude=longitude,
                source_device=source_device,
                media_items=media_items,
            )
            entry = service.create_entry(payload)
        except Exception as exc:
            st.error(str(exc))
        else:
            st.success(f"已保存。entry_id={entry.entry_id}")
            render_entry_card(entry)


def review_page() -> None:
    initialize_browser_state()
    st.markdown("### 搜索回看")
    if st.session_state["review_feedback"]:
        st.success(st.session_state["review_feedback"])
        st.session_state["review_feedback"] = ""
    query = st.text_input("关键词", placeholder="搜一句话、地点名、备注词")
    filters = st.columns(4)
    with filters[0]:
        date_from = st.date_input("开始日期", value=None)
    with filters[1]:
        date_to = st.date_input("结束日期", value=None)
    with filters[2]:
        place = st.text_input("地点筛选", placeholder="例如：上海")
    with filters[3]:
        media_type = st.selectbox("媒体类型", ["all", "text_only", "image", "video"], index=0)
    review_signature = "|".join(
        [
            query.strip(),
            date_from.isoformat() if isinstance(date_from, date) else "",
            date_to.isoformat() if isinstance(date_to, date) else "",
            place.strip(),
            media_type,
        ]
    )
    if st.session_state["review_last_signature"] != review_signature:
        st.session_state["review_last_signature"] = review_signature
        st.session_state["review_page"] = 1
    page_size = 20
    total_entries = service.store.count_entries(
        query=query,
        date_from=date_from.isoformat() if isinstance(date_from, date) else None,
        date_to=date_to.isoformat() if isinstance(date_to, date) else None,
        place=place,
        media_type=media_type,
    )
    total_pages = max(1, (total_entries + page_size - 1) // page_size)
    st.session_state["review_page"] = min(st.session_state["review_page"], total_pages)
    pager_cols = st.columns([1, 2, 1])
    if pager_cols[0].button("上一页", key="review_prev_page", disabled=st.session_state["review_page"] <= 1):
        st.session_state["review_page"] -= 1
        st.rerun()
    pager_cols[1].markdown(
        f"<div class='meta' style='text-align:center;'>第 {st.session_state['review_page']} / {total_pages} 页，共 {total_entries} 条</div>",
        unsafe_allow_html=True,
    )
    if pager_cols[2].button("下一页", key="review_next_page", disabled=st.session_state["review_page"] >= total_pages):
        st.session_state["review_page"] += 1
        st.rerun()
    offset = (st.session_state["review_page"] - 1) * page_size
    entries = service.store.list_entries(
        query=query,
        date_from=date_from.isoformat() if isinstance(date_from, date) else None,
        date_to=date_to.isoformat() if isinstance(date_to, date) else None,
        place=place,
        media_type=media_type,
        limit=page_size,
        offset=offset,
    )
    if not entries:
        st.info("没有匹配的记录。")
        return
    for entry in entries:
        render_entry_card(entry, actions_prefix="review", allow_delete=True)


def timeline_page() -> None:
    initialize_browser_state()
    st.markdown("### 时间线")
    total_months = service.store.count_timeline_months()
    if total_months == 0:
        st.info("还没有记录。")
        return
    if st.session_state["timeline_feedback"]:
        st.success(st.session_state["timeline_feedback"])
        st.session_state["timeline_feedback"] = ""
    entries_count, media_count = service.store.counts()
    st.caption(f"当前共有 {entries_count} 条记录，{media_count} 个媒体文件，分布在 {total_months} 个活跃月份。")
    all_month_buckets = service.store.timeline_months(limit=max(total_months, 1), offset=0)
    if not all_month_buckets:
        st.info("还没有可浏览的日期。")
        return
    all_months = [bucket.month for bucket in all_month_buckets]
    if st.session_state["timeline_selected_month"] not in all_months:
        st.session_state["timeline_selected_month"] = all_months[0]
    selected_month = st.session_state["timeline_selected_month"]
    if st.session_state["timeline_last_selected_month"] != selected_month:
        st.session_state["timeline_last_selected_month"] = selected_month
        st.session_state["timeline_entry_page"] = 1
    selected_month_bucket = next((bucket for bucket in all_month_buckets if bucket.month == selected_month), None)
    if selected_month_bucket is None:
        selected_month_bucket = all_month_buckets[0]
        st.session_state["timeline_selected_month"] = selected_month_bucket.month
        selected_month = selected_month_bucket.month
    total_days = service.store.count_timeline_days(selected_month)
    all_day_buckets = service.store.list_timeline_days(selected_month, limit=max(total_days, 1), offset=0)
    all_days = [bucket.day for bucket in all_day_buckets]
    if st.session_state["timeline_selected_day"] not in all_days and all_days:
        st.session_state["timeline_selected_day"] = all_days[0]
    if st.session_state["timeline_last_selected_day"] != st.session_state["timeline_selected_day"]:
        st.session_state["timeline_last_selected_day"] = st.session_state["timeline_selected_day"]
        st.session_state["timeline_entry_page"] = 1

    st.markdown('<div class="calendar-shell">', unsafe_allow_html=True)
    years = sorted({month.split("-")[0] for month in all_months}, reverse=True)
    selected_year = selected_month.split("-")[0]
    months_for_year = [month for month in all_months if month.startswith(f"{selected_year}-")]
    toolbar_cols = st.columns([2.2, 1.1, 1.1])
    with toolbar_cols[0]:
        st.markdown(
            f"""
            <div class="calendar-toolbar">
              <div>
                <div class="calendar-title">{selected_month}</div>
                <div class="calendar-subtitle">活跃日 {selected_month_bucket.active_days} · 记录 {selected_month_bucket.entry_count} · 媒体 {selected_month_bucket.image_count + selected_month_bucket.video_count}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    selected_year_value = toolbar_cols[1].selectbox(
        "年份",
        years,
        index=years.index(selected_year),
        key="timeline_year_select",
    )
    if selected_year_value != selected_year:
        months_for_new_year = [month for month in all_months if month.startswith(f"{selected_year_value}-")]
        if months_for_new_year:
            set_timeline_month(months_for_new_year[0])
            st.rerun()
    selected_month_value = toolbar_cols[2].selectbox(
        "月份",
        months_for_year,
        index=months_for_year.index(selected_month),
        format_func=month_label,
        key="timeline_month_picker",
    )
    if selected_month_value != selected_month:
        set_timeline_month(selected_month_value)
        st.rerun()
    st.markdown("<div class='calendar-head'><div>一</div><div>二</div><div>三</div><div>四</div><div>五</div><div>六</div><div>日</div></div>", unsafe_allow_html=True)
    st.markdown("<div class='calendar-hint'>日期是大号数字，条数是独立徽标。只有带徽标的日期可以点击。</div>", unsafe_allow_html=True)
    calendar_year = int(selected_month[:4])
    calendar_month = int(selected_month[5:7])
    day_counts = {int(bucket.day[-2:]): bucket.entry_count for bucket in all_day_buckets}
    month_matrix = calendar.Calendar(firstweekday=0).monthdayscalendar(calendar_year, calendar_month)
    for week_index, week in enumerate(month_matrix):
        cols = st.columns(7, gap="small")
        for day_index, day_number in enumerate(week):
            with cols[day_index]:
                if day_number == 0:
                    st.markdown("&nbsp;", unsafe_allow_html=True)
                    continue
                full_day = f"{selected_month}-{day_number:02d}"
                count = day_counts.get(day_number, 0)
                is_selected = full_day == st.session_state["timeline_selected_day"]
                badge_class = "calendar-badge calendar-badge-selected" if is_selected else "calendar-badge"
                date_class = "calendar-date" if count else "calendar-date calendar-date-muted"
                with st.container(border=True):
                    st.markdown(f"<div class='{date_class}'>{day_number}</div>", unsafe_allow_html=True)
                    if count:
                        st.markdown(f"<div class='{badge_class}'>{count} 条记录</div>", unsafe_allow_html=True)
                        if st.button(
                            "查看当天",
                            key=f"calendar_{calendar_year}_{calendar_month}_{week_index}_{day_number}",
                            type="primary" if is_selected else "secondary",
                            use_container_width=True,
                        ):
                            st.session_state["timeline_selected_day"] = full_day
                            st.session_state["timeline_last_selected_day"] = full_day
                            st.session_state["timeline_entry_page"] = 1
                            st.rerun()
                    else:
                        st.markdown("<div class='calendar-empty'>无记录</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    current_day = st.session_state["timeline_selected_day"]
    selected_bucket = service.store.get_timeline_day_bucket(current_day) if current_day else None
    with st.container(border=True):
        if selected_bucket is None:
            st.info("请选择一个日期。")
            return
        st.markdown(f"#### {current_day}")
        st.caption(f"当天共 {selected_bucket.entry_count} 条记录，图片 {selected_bucket.image_count}，视频 {selected_bucket.video_count}")
        entry_page_size = 8
        total_entries = service.store.count_entries(date_from=current_day, date_to=current_day)
        entry_total_pages = max(1, (total_entries + entry_page_size - 1) // entry_page_size)
        st.session_state["timeline_entry_page"] = min(st.session_state["timeline_entry_page"], entry_total_pages)
        entry_pager_cols = st.columns([1, 2, 1])
        if entry_pager_cols[0].button("上一页", key="timeline_entries_prev", disabled=st.session_state["timeline_entry_page"] <= 1):
            st.session_state["timeline_entry_page"] -= 1
            st.rerun()
        entry_pager_cols[1].markdown(
            f"<div class='meta' style='text-align:center;'>第 {st.session_state['timeline_entry_page']} / {entry_total_pages} 页，共 {total_entries} 条</div>",
            unsafe_allow_html=True,
        )
        if entry_pager_cols[2].button("下一页", key="timeline_entries_next", disabled=st.session_state["timeline_entry_page"] >= entry_total_pages):
            st.session_state["timeline_entry_page"] += 1
            st.rerun()
        entry_offset = (st.session_state["timeline_entry_page"] - 1) * entry_page_size
        entries = service.store.list_entries(date_from=current_day, date_to=current_day, limit=entry_page_size, offset=entry_offset)
        for entry in entries:
            render_entry_card(entry, actions_prefix="timeline", allow_delete=True)


def map_page() -> None:
    initialize_browser_state()
    st.markdown("### 地点摘要")
    place_search = st.text_input("搜索地点", key="map_place_search", placeholder="例如：静安寺")
    if st.session_state["map_last_place_search"] != place_search:
        st.session_state["map_last_place_search"] = place_search
        st.session_state["map_places_list_page"] = 1
    total_points = service.store.count_map_points(search=place_search)
    if total_points == 0:
        st.info("还没有带坐标的记录。")
        return
    if st.session_state["map_feedback"]:
        st.success(st.session_state["map_feedback"])
        st.session_state["map_feedback"] = ""
    places_page_size = 20
    places_total_pages = max(1, (total_points + places_page_size - 1) // places_page_size)
    st.session_state["map_places_list_page"] = min(st.session_state["map_places_list_page"], places_total_pages)
    places_offset = (st.session_state["map_places_list_page"] - 1) * places_page_size
    points = service.store.list_map_points(search=place_search, limit=places_page_size, offset=places_offset)
    place_names = [point.place_name for point in points]
    places_pager = st.columns([1, 2, 1])
    if places_pager[0].button("地点上一页", key="map_places_prev", disabled=st.session_state["map_places_list_page"] <= 1):
        st.session_state["map_places_list_page"] -= 1
        st.rerun()
    places_pager[1].markdown(
        f"<div class='meta' style='text-align:center;'>地点页 {st.session_state['map_places_list_page']} / {places_total_pages}，共 {total_points} 个地点</div>",
        unsafe_allow_html=True,
    )
    if places_pager[2].button("地点下一页", key="map_places_next", disabled=st.session_state["map_places_list_page"] >= places_total_pages):
        st.session_state["map_places_list_page"] += 1
        st.rerun()
    default_index = 0
    if st.session_state["map_selected_place"] in place_names:
        default_index = place_names.index(st.session_state["map_selected_place"])
    elif place_names:
        st.session_state["map_selected_place"] = place_names[0]
    selected_place = st.selectbox("选择地点", place_names, index=default_index, key="map_selected_place")
    if st.session_state["map_last_selected_place"] != selected_place:
        st.session_state["map_last_selected_place"] = selected_place
        st.session_state["map_place_page"] = 1
    selected_point = next((point for point in points if point.place_name == selected_place), None)
    if selected_point is None:
        st.info("未找到该地点。")
        return
    render_location_map(selected_point.latitude, selected_point.longitude, selected_point.place_name)
    summary_cols = st.columns([2, 1, 1])
    summary_cols[0].markdown(f"**当前地点**: {selected_point.place_name}")
    summary_cols[1].metric("记录数", selected_point.entry_count)
    summary_cols[2].caption(f"坐标 {selected_point.latitude:.5f}, {selected_point.longitude:.5f}")
    other_places = pd.DataFrame(
        [{"地点": p.place_name, "记录数": p.entry_count} for p in points]
    ) if pd is not None else None
    with st.expander("地点列表", expanded=False):
        if other_places is not None:
            st.dataframe(other_places, use_container_width=True, hide_index=True)
        else:
            for point in points:
                st.write(f"{point.place_name} ({point.entry_count})")

    page_size = 10
    total_entries = service.store.count_entries(place=selected_place)
    total_pages = max(1, (total_entries + page_size - 1) // page_size)
    st.session_state["map_place_page"] = min(st.session_state["map_place_page"], total_pages)
    pager_cols = st.columns([1, 2, 1])
    if pager_cols[0].button("上一页", key="map_prev_page", disabled=st.session_state["map_place_page"] <= 1):
        st.session_state["map_place_page"] -= 1
        st.rerun()
    pager_cols[1].markdown(
        f"<div class='meta' style='text-align:center;'>第 {st.session_state['map_place_page']} / {total_pages} 页，共 {total_entries} 条</div>",
        unsafe_allow_html=True,
    )
    if pager_cols[2].button("下一页", key="map_next_page", disabled=st.session_state["map_place_page"] >= total_pages):
        st.session_state["map_place_page"] += 1
        st.rerun()
    offset = (st.session_state["map_place_page"] - 1) * page_size
    entries = service.store.list_entries(place=selected_place, limit=page_size, offset=offset)
    st.markdown("### 该地点记录")
    for entry in entries:
        render_entry_card(entry, actions_prefix="map", allow_delete=True)


def main() -> None:
    st.set_page_config(page_title="随手记录", layout="wide")
    inject_styles()
    inject_date_picker_chinese()
    inject_lightbox()
    sidebar_toggle_button()
    service.initialize()
    st.sidebar.title("随手记录")
    page_request = st.session_state.get("page_request", "")
    if page_request:
        st.session_state["sidebar_page"] = page_request
        st.session_state["page_request"] = ""
    page = st.sidebar.radio(
        "页面",
        ["快速记录", "搜索回看", "时间线", "地点摘要", "记录详情", "编辑记录", "回收站"],
        key="sidebar_page",
    )
    st.sidebar.caption("本地优先保存到 data/ 下。")
    if page == "快速记录":
        capture_page()
    elif page == "搜索回看":
        review_page()
    elif page == "时间线":
        timeline_page()
    elif page == "地点摘要":
        map_page()
    elif page == "记录详情":
        detail_page()
    elif page == "编辑记录":
        edit_page()
    else:
        recycle_bin_page()


if __name__ == "__main__":
    main()
