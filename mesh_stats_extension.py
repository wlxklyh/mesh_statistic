import qrenderdoc as qrd
import renderdoc as rd
import struct
from typing import Dict, List, Tuple, Optional
import os
from datetime import datetime

class MeshStats:
    def __init__(self):
        self.max_x = float('-inf')
        self.max_y = float('-inf')
        self.max_z = float('-inf')
        self.min_x = float('inf')
        self.min_y = float('inf')
        self.min_z = float('inf')
        self.vertex_count = 0
    
    def update(self, x: float, y: float, z: float):
        self.max_x = max(self.max_x, x)
        self.max_y = max(self.max_y, y)
        self.max_z = max(self.max_z, z)
        self.min_x = min(self.min_x, x)
        self.min_y = min(self.min_y, y)
        self.min_z = min(self.min_z, z)
    
    def is_valid(self) -> bool:
        return self.vertex_count > 0 and self.max_x != float('-inf')
    
    def get_size(self) -> Tuple[float, float, float]:
        if not self.is_valid():
            return (0, 0, 0)
        return (self.max_x - self.min_x, 
                self.max_y - self.min_y, 
                self.max_z - self.min_z)
    
    def get_center(self) -> Tuple[float, float, float]:
        if not self.is_valid():
            return (0, 0, 0)
        return ((self.max_x + self.min_x) * 0.5,
                (self.max_y + self.min_y) * 0.5,
                (self.max_z + self.min_z) * 0.5)

class MeshStatsExtension:
    def __init__(self, ctx: qrd.CaptureContext):
        self.ctx = ctx
    
    def get_replay_controller(self):
        replay_manager = self.ctx.Replay()

        # 存储controller的引用，用于在回调中使用
        self.current_controller = None
        
        def controller_callback(controller):
            self.current_controller = controller
        
        # 使用InvokeCallback来获取controller
        replay_manager.BlockInvoke(controller_callback)

        return self.current_controller if replay_manager else None
    
    def find_position_attribute(self, mesh_format: rd.MeshFormat) -> Optional[int]:
        """查找位置属性的索引"""
        print(f"mesh_format:{mesh_format.format.Name()}")
        if not mesh_format.attributes:
            return None
            
        # 查找位置属性
        for i, attr in enumerate(mesh_format.attributes):
            # 检查常见的位置属性名称
            name_lower = attr.name.lower() if attr.name else ""
            if any(pos_name in name_lower for pos_name in ['position', 'pos', 'vertex']):
                return i
            # 如果没有找到命名的位置属性，使用第一个语义索引为0的属性
            if attr.semanticIndex == 0 and attr.format.compCount >= 3:
                return i
        return None
    
    def parse_vertex_data(self, vertex_data: bytes, mesh_format: rd.MeshFormat, 
                         position_attr_index: int) -> MeshStats:
        """解析顶点数据"""
        stats = MeshStats()
        
        if not vertex_data or not mesh_format.attributes:
            return stats
        
        position_attr = mesh_format.attributes[position_attr_index]
        vertex_stride = mesh_format.vertexByteStride
        vertex_count = len(vertex_data) // vertex_stride if vertex_stride > 0 else 0
        
        for i in range(vertex_count):
            try:
                offset = i * vertex_stride + position_attr.byteOffset
                
                # 确保不会越界
                if offset + 12 > len(vertex_data):  # 3个float = 12字节
                    break
                
                # 根据格式解析位置数据
                if position_attr.format.compType == rd.CompType.Float and position_attr.format.compCount >= 3:
                    x, y, z = struct.unpack_from('<fff', vertex_data, offset)
                    stats.update(x, y, z)
                    stats.vertex_count += 1
                elif position_attr.format.compType == rd.CompType.SInt and position_attr.format.compCount >= 3:
                    x, y, z = struct.unpack_from('<iii', vertex_data, offset)
                    stats.update(float(x), float(y), float(z))
                    stats.vertex_count += 1
            except (struct.error, IndexError) as e:
                print(f"Error parsing vertex {i}: {e}")
                break
        
        return stats
    
    def get_mesh_stats_for_event(self, event_id: int) -> Optional[MeshStats]:
        """获取指定事件的mesh统计信息"""
        controller = self.get_replay_controller()
        if not controller:
            return None
        
        # 获取顶点输入数据
        print(f"mesh_input 0000")

        # 存储controller的引用，用于在回调中使用
        self.mesh_input = None

        def mesh_input_callback(controller):
            self.mesh_input = controller.GetPostVSData(event_id, 0, rd.MeshDataStage.VSIn)

        replay_manager = self.ctx.Replay()

        replay_manager.BlockInvoke(mesh_input_callback)

        print(f"mesh_input 1111")
        mesh_input = self.mesh_input
        if not mesh_input:
            return None

        # 查找位置属性
        position_attr_index = self.find_position_attribute(mesh_input)
        if position_attr_index is None:
            return None

        # 获取顶点缓冲区数据
        try:
            vertex_data = controller.GetBufferData(
                mesh_input.vertexResourceId,
                mesh_input.vertexByteOffset,
                mesh_input.vertexByteStride * mesh_input.numIndices
            )
        except Exception as e:
            print(f"Failed to get buffer data for event {event_id}: {e}")
            return None

        if not vertex_data:
            return None

        # 解析顶点数据
        stats = self.parse_vertex_data(vertex_data, mesh_input, position_attr_index)
        return stats if stats.is_valid() else None

    
    def get_current_event_id(self) -> int:
        """获取当前选中的事件ID"""
        return self.ctx.CurEvent()

    
    def show_current_mesh_stats(self,a,b):
        print(f"a:{a} b:{b}")
        """显示当前选中事件的mesh统计信息"""
        try:
            current_event = self.get_current_event_id()
            if current_event == 0:
                print("No event selected or capture not loaded")
                return
                
            stats = self.get_mesh_stats_for_event(current_event)
            
            if not stats:
                print(f"No mesh stats available for event {current_event}")
                return
            
            self.print_mesh_stats(current_event, stats)
        except Exception as e:
            print(f"Error showing current mesh stats: {e}")
    
    def show_all_mesh_stats(self,a,b):
        """显示所有draw call的mesh统计信息"""
        controller = self.get_replay_controller()
        if not controller:
            print("No replay controller available")
            return
        
        try:
            actions = controller.GetActionList()
            draw_calls = [action for action in actions if action.flags & rd.ActionFlags.Drawcall]
            
            print(f"\n=== All Mesh Statistics ({len(draw_calls)} draw calls) ===")
            
            total_vertices = 0
            global_stats = MeshStats()
            processed_count = 0
            
            for action in draw_calls:
                stats = self.get_mesh_stats_for_event(action.eventId)
                if stats and stats.is_valid():
                    self.print_mesh_stats(action.eventId, stats, action.customName)
                    
                    # 更新全局统计
                    total_vertices += stats.vertex_count
                    processed_count += 1
                    
                    if not global_stats.is_valid():
                        global_stats.max_x = stats.max_x
                        global_stats.max_y = stats.max_y
                        global_stats.max_z = stats.max_z
                        global_stats.min_x = stats.min_x
                        global_stats.min_y = stats.min_y
                        global_stats.min_z = stats.min_z
                    else:
                        global_stats.max_x = max(global_stats.max_x, stats.max_x)
                        global_stats.max_y = max(global_stats.max_y, stats.max_y)
                        global_stats.max_z = max(global_stats.max_z, stats.max_z)
                        global_stats.min_x = min(global_stats.min_x, stats.min_x)
                        global_stats.min_y = min(global_stats.min_y, stats.min_y)
                        global_stats.min_z = min(global_stats.min_z, stats.min_z)
            
            if processed_count > 0:
                # 显示全局统计
                print(f"\n=== Global Scene Statistics ===")
                print(f"Processed Draw Calls: {processed_count}")
                print(f"Total Vertices: {total_vertices}")
                print(f"Global Bounds:")
                print(f"  Max: ({global_stats.max_x:.3f}, {global_stats.max_y:.3f}, {global_stats.max_z:.3f})")
                print(f"  Min: ({global_stats.min_x:.3f}, {global_stats.min_y:.3f}, {global_stats.min_z:.3f})")
                size_x, size_y, size_z = global_stats.get_size()
                print(f"  Size: ({size_x:.3f}, {size_y:.3f}, {size_z:.3f})")
                center_x, center_y, center_z = global_stats.get_center()
                print(f"  Center: ({center_x:.3f}, {center_y:.3f}, {center_z:.3f})")
            else:
                print("No valid mesh data found in any draw calls")
                
        except Exception as e:
            print(f"Error showing all mesh stats: {e}")
    
    def print_mesh_stats(self, event_id: int, stats: MeshStats, action_name: str = ""):
        """打印mesh统计信息"""
        print(f"\n--- Event {event_id}" + (f" ({action_name})" if action_name else "") + " ---")
        print(f"Vertex Count: {stats.vertex_count}")
        print(f"Bounds:")
        print(f"  Max X: {stats.max_x:.6f}")
        print(f"  Max Y: {stats.max_y:.6f}")
        print(f"  Max Z: {stats.max_z:.6f}")
        print(f"  Min X: {stats.min_x:.6f}")
        print(f"  Min Y: {stats.min_y:.6f}")
        print(f"  Min Z: {stats.min_z:.6f}")
        
        size_x, size_y, size_z = stats.get_size()
        print(f"Size:")
        print(f"  X: {size_x:.6f}")
        print(f"  Y: {size_y:.6f}")
        print(f"  Z: {size_z:.6f}")
        
        center_x, center_y, center_z = stats.get_center()
        print(f"Center:")
        print(f"  X: {center_x:.6f}")
        print(f"  Y: {center_y:.6f}")
        print(f"  Z: {center_z:.6f}")
    
    def export_mesh_stats(self):
        """导出mesh统计信息到文件"""
        controller = self.get_replay_controller()
        if not controller:
            print("No replay controller available")
            return
        
        try:
            filename = f"mesh_stats_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(f"Mesh Statistics Export\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("="*50 + "\n\n")
                
                actions = controller.GetActionList()
                draw_calls = [action for action in actions if action.flags & rd.ActionFlags.Drawcall]
                
                for action in draw_calls:
                    stats = self.get_mesh_stats_for_event(action.eventId)
                    if stats and stats.is_valid():
                        f.write(f"Event {action.eventId} ({action.customName})\n")
                        f.write(f"Vertices: {stats.vertex_count}\n")
                        f.write(f"Max: ({stats.max_x:.6f}, {stats.max_y:.6f}, {stats.max_z:.6f})\n")
                        f.write(f"Min: ({stats.min_x:.6f}, {stats.min_y:.6f}, {stats.min_z:.6f})\n")
                        size_x, size_y, size_z = stats.get_size()
                        f.write(f"Size: ({size_x:.6f}, {size_y:.6f}, {size_z:.6f})\n")
                        center_x, center_y, center_z = stats.get_center()
                        f.write(f"Center: ({center_x:.6f}, {center_y:.6f}, {center_z:.6f})\n")
                        f.write("-" * 30 + "\n")
            
            print(f"Mesh statistics exported to: {os.path.abspath(filename)}")
            
        except Exception as e:
            print(f"Failed to export mesh statistics: {e}")
