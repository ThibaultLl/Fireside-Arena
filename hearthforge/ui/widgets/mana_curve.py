"""Répartition des cartes du deck par coût."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLabel, QProgressBar, QWidget


class ManaCurve(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.bars = []
        for cost in range(8):
            label = str(cost) if cost < 7 else "7+"
            bar = QProgressBar()
            bar.setOrientation(Qt.Orientation.Vertical)
            bar.setTextVisible(False)
            bar.setFixedSize(16, 52)
            bar.setStyleSheet(
                "QProgressBar { background: #1e293b; border: 0; border-radius: 3px; }"
                "QProgressBar::chunk { background: #0ea5e9; border-radius: 3px; }"
            )
            layout.addWidget(bar, 0, cost, Qt.AlignmentFlag.AlignHCenter)
            layout.addWidget(QLabel(label), 1, cost, Qt.AlignmentFlag.AlignHCenter)
            self.bars.append(bar)
        self.update_costs([])

    def update_costs(self, costs: list[int]) -> None:
        counts = [0] * 8
        for cost in costs:
            counts[min(7, max(0, cost))] += 1
        maximum = max(1, *counts)
        for index, (bar, count) in enumerate(zip(self.bars, counts)):
            bar.setRange(0, maximum)
            bar.setValue(count)
            label = str(index) if index < 7 else "7+"
            bar.setToolTip(f"{label} mana · {count} carte(s)")
            bar.setAccessibleName(bar.toolTip())
