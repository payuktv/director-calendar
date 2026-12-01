"""Mark or remove vacation for an inclusive range of local calendar dates."""
from PySide6.QtWidgets import QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QVBoxLayout

from .date_picker import install_date_picker
from .i18n import tr, ui_locale
from .inspector import plain_label, text_label
from .widget_text import form_row, localized


class VacationDialog(QDialog):
    def __init__(self, store, day, parent=None):
        super().__init__(parent)
        self.store = store
        self.setWindowTitle(tr('Отпуск на выбранные даты'))
        self.resize(480, 240)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)

        caption = text_label('Даты включительно. План на эти дни исключается из расчётов. События и факт сохраняются.', 'Muted')
        caption.setWordWrap(True)
        layout.addWidget(caption)
        form = QFormLayout()
        self.start = QDateEdit(day)
        self.end = QDateEdit(day)
        for label, control in (('С', self.start), ('По', self.end)):
            control.setLocale(ui_locale())
            control.setDisplayFormat('dd.MM.yyyy')
            install_date_picker(control)
            localized(control, accessibleName=label)
            form_row(form, label, control)
        self.end.setMinimumDate(day)
        self.start.dateChanged.connect(self.end.setMinimumDate)
        layout.addLayout(form)
        self.error = plain_label('', 'DangerText')
        self.error.setWordWrap(True)
        self.error.hide()
        self.start.dateChanged.connect(self.error.hide)
        self.end.dateChanged.connect(self.error.hide)
        layout.addWidget(self.error)
        layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        localized(cancel, text='Отмена')
        cancel.setDefault(True)
        self.mark_button = buttons.addButton(tr('Отметить отпуск'), QDialogButtonBox.ButtonRole.ActionRole)
        self.mark_button.setObjectName('Primary')
        self.mark_button.setAutoDefault(False)
        self.mark_button.clicked.connect(lambda: self._save(True))
        self.remove_button = buttons.addButton(tr('Снять отметку об отпуске'), QDialogButtonBox.ButtonRole.ActionRole)
        self.remove_button.setAutoDefault(False)
        self.remove_button.clicked.connect(lambda: self._save(False))
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self, active):
        try:
            self.store.set_vacation(self.start.date().toString('yyyy-MM-dd'),
                                    self.end.date().toString('yyyy-MM-dd'), active=active)
        except ValueError as exc:
            self.error.setText(str(exc))
            self.error.show()
        else:
            self.accept()
