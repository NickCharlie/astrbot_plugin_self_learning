"""
Unit tests for core design patterns module

Tests the design pattern implementations:
- AsyncServiceBase lifecycle management
- ServiceRegistry (singleton + registry pattern)
"""
import pytest
from unittest.mock import AsyncMock

from astrbot_plugin_self_learning.core.interfaces import ServiceLifecycle
from astrbot_plugin_self_learning.core.patterns import (
    AsyncServiceBase,
    ServiceRegistry,
    SingletonABCMeta,
)
import sys
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
PARENT = PACKAGE_ROOT.parent
if str(PARENT) not in sys.path:
    sys.path.insert(0, str(PARENT))


@pytest.mark.unit
@pytest.mark.core
class TestAsyncServiceBase:
    """Test AsyncServiceBase lifecycle management."""

    def _create_service(self, name: str = "test_service") -> AsyncServiceBase:
        """Helper to create a concrete service instance."""
        return AsyncServiceBase(name)

    def test_initial_status_is_created(self):
        """Test service starts in CREATED state."""
        service = self._create_service()
        assert service.status == ServiceLifecycle.CREATED

    @pytest.mark.asyncio
    async def test_start_transitions_to_running(self):
        """Test starting service transitions to RUNNING."""
        service = self._create_service()

        result = await service.start()

        assert result is True
        assert service.status == ServiceLifecycle.RUNNING

    @pytest.mark.asyncio
    async def test_start_already_running(self):
        """Test starting already running service returns True."""
        service = self._create_service()
        await service.start()

        result = await service.start()

        assert result is True
        assert service.status == ServiceLifecycle.RUNNING

    @pytest.mark.asyncio
    async def test_stop_transitions_to_stopped(self):
        """Test stopping service transitions to STOPPED."""
        service = self._create_service()
        await service.start()

        result = await service.stop()

        assert result is True
        assert service.status == ServiceLifecycle.STOPPED

    @pytest.mark.asyncio
    async def test_stop_already_stopped(self):
        """Test stopping already stopped service returns True."""
        service = self._create_service()
        await service.start()
        await service.stop()

        result = await service.stop()

        assert result is True
        assert service.status == ServiceLifecycle.STOPPED

    @pytest.mark.asyncio
    async def test_restart(self):
        """Test restarting service."""
        service = self._create_service()
        await service.start()

        result = await service.restart()

        assert result is True
        assert service.status == ServiceLifecycle.RUNNING

    @pytest.mark.asyncio
    async def test_is_running(self):
        """Test is_running check."""
        service = self._create_service()

        assert await service.is_running() is False

        await service.start()
        assert await service.is_running() is True

        await service.stop()
        assert await service.is_running() is False

    @pytest.mark.asyncio
    async def test_health_check(self):
        """Test health check reflects running state."""
        service = self._create_service()

        assert await service.health_check() is False

        await service.start()
        assert await service.health_check() is True

    @pytest.mark.asyncio
    async def test_start_failure_transitions_to_error(self):
        """Test service transitions to ERROR on start failure."""
        service = self._create_service()
        service._do_start = AsyncMock(side_effect=RuntimeError("init failed"))

        result = await service.start()

        assert result is False
        assert service.status == ServiceLifecycle.ERROR

    @pytest.mark.asyncio
    async def test_stop_failure_transitions_to_error(self):
        """Test service transitions to ERROR on stop failure."""
        service = self._create_service()
        await service.start()
        service._do_stop = AsyncMock(side_effect=RuntimeError("cleanup failed"))

        result = await service.stop()

        assert result is False
        assert service.status == ServiceLifecycle.ERROR


@pytest.mark.unit
@pytest.mark.core
class TestServiceRegistry:
    """Test ServiceRegistry (singleton + registry pattern)."""

    def _create_fresh_registry(self) -> ServiceRegistry:
        """Create a fresh registry by clearing singleton cache."""
        # Clear singleton instance to avoid test pollution
        SingletonABCMeta._instances.pop(ServiceRegistry, None)
        return ServiceRegistry(service_stop_timeout=2)

    def test_register_service(self):
        """Test registering a service."""
        registry = self._create_fresh_registry()
        service = AsyncServiceBase("test_svc")

        registry.register_service("test_svc", service)

        assert registry.get_service("test_svc") is service

    def test_get_nonexistent_service(self):
        """Test getting a nonexistent service returns None."""
        registry = self._create_fresh_registry()

        assert registry.get_service("nonexistent") is None

    def test_unregister_service(self):
        """Test unregistering a service."""
        registry = self._create_fresh_registry()
        service = AsyncServiceBase("test_svc")
        registry.register_service("test_svc", service)

        result = registry.unregister_service("test_svc")

        assert result is True
        assert registry.get_service("test_svc") is None

    def test_unregister_nonexistent_service(self):
        """Test unregistering a nonexistent service returns False."""
        registry = self._create_fresh_registry()

        result = registry.unregister_service("nonexistent")

        assert result is False

    @pytest.mark.asyncio
    async def test_stop_all_services(self):
        """Test stopping all registered services."""
        registry = self._create_fresh_registry()
        svc1 = AsyncServiceBase("svc1")
        svc2 = AsyncServiceBase("svc2")
        registry.register_service("svc1", svc1)
        registry.register_service("svc2", svc2)
        await svc1.start()
        await svc2.start()

        result = await registry.stop_all_services()

        assert result is True
        assert svc1.status == ServiceLifecycle.STOPPED
        assert svc2.status == ServiceLifecycle.STOPPED

    def test_get_service_status(self):
        """Test getting status of all registered services."""
        registry = self._create_fresh_registry()
        svc = AsyncServiceBase("svc1")
        registry.register_service("svc1", svc)

        status = registry.get_service_status()

        assert "svc1" in status
        assert status["svc1"] == "created"
