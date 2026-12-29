"""Activity categories in display order. Use member names as stable keys."""

from enum import StrEnum


class Category(StrEnum):
    ENEMY_DAMAGE = "Урон вражеским игрокам"
    FRIENDLY_DAMAGE = "Урон по союзным игрокам"
    ENEMY_STRUCTURE_DAMAGE = "Урон структурам/транспорту врага"
    FRIENDLY_STRUCTURE_DAMAGE = "Урон по союзным строениям/транспорту"
    BUILDING = "Союзная постройка"
    REPAIR = "Союзный ремонт"
    HEALING = "Лечение союзников"
    REVIVES = "Оживления союзников"
    VEHICLES_CAPTURED = "Vehicles Captured By Enemy"
    NEUTRAL_VEHICLE_SELF_DAMAGE = "Самоурон транспорта (Нейтрального)"
    COLONIAL_VEHICLE_SELF_DAMAGE = "Самоурон транспорта (Колонистов)"
    WARDEN_VEHICLE_SELF_DAMAGE = "Самоурон транспорта (Варденов)"
    MATERIALS_SUBMITTED = "Материалов сдано"
    MATERIALS_GATHERED = "Добытые материалы"
    SUPPLIES_DELIVERED = "Поставленных припасов"
