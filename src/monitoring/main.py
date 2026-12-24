import asyncio
from datetime import datetime
from os import mkdir
from pathlib import Path

import httpx
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Footer, Header, Input

DATA_FILE = Path("urls.txt")


class UrlMonitorApp(App):
    CSS = """
    #input-bar {
        height: auto;
        padding: 1;
        background: $panel;
        align: left middle;
    }
    #url-input {
        width: 3fr;
        margin-right: 1;
    }
    #interval-input {
        width: 1fr;
        margin-right: 1;
    }
    #add-btn {
        width: auto;
    }
    DataTable {
        height: 1fr;
        border: solid $accent;
    }
    """

    BINDINGS = [
        Binding("q", "quit", "Выход"),
        Binding("d", "delete_row", "Удалить строку"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.tasks: dict[str, asyncio.Task] = {}
        self.row_counter = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="input-bar"):
            yield Input(placeholder="https://example.com", id="url-input")
            yield Input(placeholder="Интервал (сек)", id="interval-input", type="integer")
            yield Button("Add", variant="primary", id="add-btn")
        yield DataTable(id="url-table", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns("URL", "Интервал (с)", "Статус", "Код ответа", "Последняя проверка")
        self.load_from_file()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-btn":
            self.handle_add()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        # Позволяет добавлять запись по нажатию Enter в любом из полей ввода
        self.handle_add()

    def handle_add(self) -> None:
        url_input = self.query_one("#url-input", Input)
        interval_input = self.query_one("#interval-input", Input)

        url = url_input.value.strip()
        interval_str = interval_input.value.strip()

        if not url:
            self.notify("Введите URL", severity="error")
            return

        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        try:
            interval = int(interval_str)
            if interval <= 0:
                raise ValueError
        except ValueError:
            self.notify("Интервал должен быть целым числом > 0", severity="error")
            return

        self.add_url_entry(url, interval, save=True)
        url_input.value = ""
        interval_input.value = ""
        url_input.focus()

    def add_url_entry(self, url: str, interval: int, save: bool = True) -> None:
        table = self.query_one(DataTable)
        self.row_counter += 1
        row_key = f"row_{self.row_counter}"

        table.add_row(url, str(interval), "Ожидание...", "-", "-", key=row_key)

        # Запускаем фоновую задачу проверки для этой строки
        task = asyncio.create_task(self.monitor_url(row_key, url, interval))
        self.tasks[row_key] = task

        if save:
            self.save_to_file()

    async def monitor_url(self, row_key: str, url: str, interval: int) -> None:
        table = self.query_one(DataTable)
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            while True:
                now = datetime.now().strftime("%H:%M:%S")
                try:
                    response = await client.get(url)
                    code = str(response.status_code)
                    status = "OK" if response.is_success else "Ошибка"
                except httpx.RequestError:
                    code = "ERR"
                    status = "Недоступен"
                except asyncio.CancelledError:
                    break

                # Обновляем ячейки таблицы, если строка еще существует
                if row_key in self.tasks:
                    table.update_cell(row_key, "Статус", status)
                    table.update_cell(row_key, "Код ответа", code)
                    table.update_cell(row_key, "Последняя проверка", now)

                await asyncio.sleep(interval)

    def action_delete_row(self) -> None:
        table = self.query_one(DataTable)
        if table.row_count == 0:
            return

        # Получаем ключ текущей выбранной курсором строки
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        key_str = row_key.value

        # Останавливаем фоновую задачу
        if key_str in self.tasks:
            self.tasks[key_str].cancel()
            del self.tasks[key_str]

        table.remove_row(row_key)
        self.save_to_file()
        self.notify("Запись удалена")

    def save_to_file(self) -> None:
        table = self.query_one(DataTable)
        lines = []
        for row_key in table.rows:
            row_data = table.get_row(row_key)
            url, interval = row_data[0], row_data[1]
            lines.append(f"{url}|{interval}")
        DATA_FILE.write_text("\n".join(lines), encoding="utf-8")

    def load_from_file(self) -> None:
        if not DATA_FILE.exists():
            return
        for line in DATA_FILE.read_text(encoding="utf-8").splitlines():
            if "|" in line:
                url, interval_str = line.split("|", 1)
                if interval_str.isdigit():
                    self.add_url_entry(url, int(interval_str), save=False)

    async def on_unmount(self) -> None:
        # Корректно завершаем все фоновые задачи при выходе
        for task in self.tasks.values():
            task.cancel()

def main():
    app = UrlMonitorApp()
    app.run()


if __name__ == "__main__":
    main()
    