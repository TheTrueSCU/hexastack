"""NiceGUI reactive presentation adapter and DevTools dashboard."""

from hexastack_ui.adapters.nicegui.components import (
    action_group_row,
    configure_responsive_drawer,
    render_kv_strip,
    toolbar_row,
)
from hexastack_ui.adapters.nicegui.devtools import mount_devtools_dashboard
from hexastack_ui.adapters.nicegui.dispatch import (
    dispatch_command,
    dispatch_query,
)
from hexastack_ui.adapters.nicegui.page import (
    check_nicegui_installed,
    mount_static_assets,
    mount_ui_app,
    register_responsive_layout,
    resolve_static_dir,
    ui_page,
)
from hexastack_ui.adapters.nicegui.pwa import (
    build_web_manifest,
    mount_pwa_assets,
    render_pwa_head_tags,
)
from hexastack_ui.adapters.nicegui.tables import (
    build_mobile_card_slot,
    create_responsive_table,
    mark_secondary_columns,
)

__all__ = [
    "action_group_row",
    "build_mobile_card_slot",
    "build_web_manifest",
    "check_nicegui_installed",
    "configure_responsive_drawer",
    "create_responsive_table",
    "dispatch_command",
    "dispatch_query",
    "mark_secondary_columns",
    "mount_devtools_dashboard",
    "mount_pwa_assets",
    "mount_static_assets",
    "mount_ui_app",
    "register_responsive_layout",
    "render_kv_strip",
    "render_pwa_head_tags",
    "resolve_static_dir",
    "toolbar_row",
    "ui_page",
]
