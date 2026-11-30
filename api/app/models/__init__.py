"""SQLAlchemy-модели всех 14 таблиц схемы ``toirprof``."""

from app.models.base import Base
from app.models.crew import Crew, CrewMember
from app.models.equipment import Equipment, EquipmentStatusHistory
from app.models.maintenance_type import MaintenanceType
from app.models.material import Material
from app.models.reference import Role, Workshop
from app.models.schedule import MaintenanceSchedule
from app.models.user import User
from app.models.work_order import (
    OperationLog,
    WorkOrder,
    WorkOrderCounter,
    WorkOrderMaterial,
)

__all__ = [
    "Base",
    "Crew",
    "CrewMember",
    "Equipment",
    "EquipmentStatusHistory",
    "MaintenanceSchedule",
    "MaintenanceType",
    "Material",
    "OperationLog",
    "Role",
    "User",
    "WorkOrder",
    "WorkOrderCounter",
    "WorkOrderMaterial",
    "Workshop",
]
