
import abc
from typing import Dict, Optional

from astrbot.api import logger


from .interfaces import IAsyncService, ServiceLifecycle


class SingletonABCMeta(abc.ABCMeta):
    """结合单例和ABC的元类"""
    _instances = {}
    
    def __call__(cls, *args, **kwargs):
        if cls not in cls._instances:
            cls._instances[cls] = super().__call__(*args, **kwargs)
        return cls._instances[cls]


class AsyncServiceBase(IAsyncService):
    """异步服务基类"""
    
    def __init__(self, name: str):
        self.name = name
        self._status = ServiceLifecycle.CREATED
        self._logger = logger
    
    @property
    def status(self) -> ServiceLifecycle:
        return self._status
    
    async def _change_status(self, new_status: ServiceLifecycle):
        """改变服务状态"""
        old_status = self._status
        self._status = new_status
        self._logger.info(f"服务状态变更: {old_status.value} -> {new_status.value}")
    
    async def start(self) -> bool:
        """启动服务"""
        try:
            if self._status == ServiceLifecycle.RUNNING:
                return True
            
            await self._change_status(ServiceLifecycle.INITIALIZING)
            success = await self._do_start()
            
            if success:
                await self._change_status(ServiceLifecycle.RUNNING)
                self._logger.info("服务启动成功")
            else:
                await self._change_status(ServiceLifecycle.ERROR)
                self._logger.error("服务启动失败")
            
            return success
            
        except Exception as e:
            await self._change_status(ServiceLifecycle.ERROR)
            self._logger.error(f"服务启动异常: {e}")
            return False
    
    async def stop(self) -> bool:
        """停止服务"""
        try:
            if self._status == ServiceLifecycle.STOPPED:
                return True
            
            await self._change_status(ServiceLifecycle.STOPPING)
            success = await self._do_stop()
            
            if success:
                await self._change_status(ServiceLifecycle.STOPPED)
                self._logger.info("服务停止成功")
            else:
                await self._change_status(ServiceLifecycle.ERROR)
                self._logger.error("服务停止失败")
            
            return success
            
        except Exception as e:
            await self._change_status(ServiceLifecycle.ERROR)
            self._logger.error(f"服务停止异常: {e}")
            return False
    
    async def restart(self) -> bool:
        """重启服务"""
        self._logger.info("重启服务")
        return await self.stop() and await self.start()
    
    async def is_running(self) -> bool:
        """检查服务是否正在运行"""
        return self._status == ServiceLifecycle.RUNNING
    
    async def health_check(self) -> bool:
        """健康检查"""
        return self._status == ServiceLifecycle.RUNNING
    
    async def _do_start(self) -> bool:
        """子类实现具体启动逻辑"""
        return True
    
    async def _do_stop(self) -> bool:
        """子类实现具体停止逻辑"""
        return True


class ServiceRegistry(metaclass=SingletonABCMeta):
    """服务注册表 - 管理所有服务实例"""

    def __init__(self, service_stop_timeout: int = 5):
        self._services: Dict[str, IAsyncService] = {}
        self._logger = logger
        self.service_stop_timeout = service_stop_timeout
    
    def register_service(self, name: str, service: IAsyncService):
        """注册服务"""
        self._services[name] = service
        self._logger.info(f"注册服务: {name}")
    
    def get_service(self, name: str) -> Optional[IAsyncService]:
        """获取服务"""
        return self._services.get(name)
    
    def unregister_service(self, name: str) -> bool:
        """注销服务"""
        if name in self._services:
            del self._services[name]
            self._logger.info(f"注销服务: {name}")
            return True
        return False
    
    async def stop_all_services(self) -> bool:
        """停止所有服务（每个服务带超时，避免卡死）"""
        import asyncio

        self._logger.info("停止所有服务")
        results = []

        for name, service in self._services.items():
            try:
                if hasattr(service, 'stop') and callable(getattr(service, 'stop')):
                    result = await asyncio.wait_for(
                        service.stop(),
                        timeout=self.service_stop_timeout,
                    )
                    results.append(result)
                    if not result:
                        self._logger.error(f"服务 {name} 停止失败")
                    else:
                        self._logger.info(f"服务 {name} 已停止")
                else:
                    self._logger.warning(f"服务 {name} 没有stop方法，跳过停止")
                    results.append(True)
            except asyncio.TimeoutError:
                self._logger.warning(
                    f"服务 {name} 停止超时 ({self.service_stop_timeout}s)，跳过"
                )
                results.append(False)
            except Exception as e:
                self._logger.error(f"停止服务 {name} 异常: {e}")
                results.append(False)

        return all(results)
    
    def get_service_status(self) -> Dict[str, str]:
        """获取所有服务状态"""
        result = {}
        for name, service in self._services.items():
            status = getattr(service, 'status', None)
            if status is not None:
                result[name] = status.value if hasattr(status, 'value') else str(status)
            else:
                # 没有 status 属性的服务，通过 _started 推断状态
                started = getattr(service, '_started', False)
                result[name] = ServiceLifecycle.RUNNING.value if started else ServiceLifecycle.CREATED.value
        return result
