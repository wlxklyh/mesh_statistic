import qrenderdoc as qrd
from .mesh_stats_extension import MeshStatsExtension



import renderdoc as rd

class TextDisplayWindow:
    def __init__(self, pyrenderdoc):
        self.pyrenderdoc = pyrenderdoc

    def show_text_window(self):
        # 创建一个窗口来显示文本
        text = "这是一个显示文本的弹窗！你可以在这里放置更多的文本内容。"
        
        # 使用 RenderDoc API 创建一个弹窗（Dockable Panel）
        panel = self.pyrenderdoc.CreateDockableWindow("Text Display Window", 300, 200)
        
        # 将文本添加到这个窗口中
        panel.SetText(text)
        
        # 显示窗口
        panel.Show()


# 全局变量
mesh_stats_ext = None

def register(version: str, ctx: qrd.CaptureContext):

    ctx.ShowDiagnosticLogView()


    """RenderDoc扩展注册函数"""
    global mesh_stats_ext
    
    print(f"Registering Mesh Statistics Extension for RenderDoc version {version}")
    
    # 创建扩展实例
    mesh_stats_ext = MeshStatsExtension(ctx)
    
    # 获取扩展管理器
    ext_manager = ctx.Extensions()
    
    # 注册回调函数 - 正确的方式是注册到Panel菜单或其他菜单类型
    try:
        # 尝试注册Panel菜单项
        ext_manager.RegisterPanelMenu(qrd.PanelMenu.EventBrowser, 
                                      ["Mesh Statistics"], 
                                      mesh_stats_ext.show_current_mesh_stats)
        
        ext_manager.RegisterPanelMenu(qrd.PanelMenu.EventBrowser,
                                      ["All Mesh Statistics"],
                                      mesh_stats_ext.show_all_mesh_stats)
        
        ext_manager.RegisterPanelMenu(qrd.PanelMenu.EventBrowser,
                                      ["Export Mesh Stats"], 
                                      mesh_stats_ext.export_mesh_stats)
    except Exception as e:
        print(f"Failed to register panel menu: {e}")
        
        # 如果Panel菜单注册失败，尝试其他方式
        try:
            # 创建一个简单的回调包装器
            def show_current():
                mesh_stats_ext.show_current_mesh_stats()
            
            def show_all():
                mesh_stats_ext.show_all_mesh_stats()
            
            def export_stats():
                mesh_stats_ext.export_mesh_stats()
            
            # 注册为工具菜单
            ext_manager.RegisterMenuItem(qrd.ContextMenu.EventBrowser_Event, "Mesh Statistics", show_current)
            ext_manager.RegisterMenuItem(qrd.ContextMenu.EventBrowser_Event, "All Mesh Statistics", show_all)
            ext_manager.RegisterMenuItem(qrd.ContextMenu.EventBrowser_Event, "Export Mesh Stats", export_stats)
            
        except Exception as e2:
            print(f"Failed to register context menu: {e2}")
    
    print("Mesh Statistics Extension registered successfully")

def unregister():
    """扩展卸载函数"""
    global mesh_stats_ext
    print("Unregistering Mesh Statistics Extension")
    mesh_stats_ext = None
