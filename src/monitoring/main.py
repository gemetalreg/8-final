import asyncio
from datetime import datetime
from pathlib import Path

import httpx
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, DataTable, Footer, Header, Input

DATA_FILE = Path(__file__).parent / "urls.txt"


class URLMonitorApp(App):
    CSS = """
    Screen {
        layout: vertical;
    }
    #input-bar {
        height: auto;
        padding: 1;
        background: $panel;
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
    }
    """

    BINDINGS = [
        Binding("q", "quit", "Выход"),
        Binding("d", "delete_row", "Удалить выбранную строку"),
    ]

    def __init__(self):
        super().__init__()
        # Словарь для хранения фоновых задач и данных: {row_key: {"url": str, "interval": int, "task": Task}}
        self.monitors: dict = {}

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical():
            with Horizontal(id="input-bar"):
                yield Input(placeholder="https://example.com", id="url-input")
                yield Input(placeholder="Интервал (сек)", id="interval-input", type="integer")
                yield Button("Add", id="add-btn", variant="primary")
            yield DataTable(id="urls-table", cursor_type="row")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#urls-table", DataTable)
        # Задаем явные ключи (key) для каждой колонки, чтобы update_cell работал корректно
        table.add_column("URL", key="url")
        table.add_column("Интервал (с)", key="interval")
        table.add_column("Статус", key="status")
        table.add_column("Код ответа", key="code")
        table.add_column("Последняя проверка", key="checked")

        self.load_from_file()

    def load_from_file(self) -> None:
        """Чтение сохраненных URL из txt при запуске."""
        if not DATA_FILE.exists():
            return
        for line in DATA_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or "," not in line:
                continue
            url, interval_str = line.rsplit(",", 1)
            if interval_str.isdigit() and int(interval_str) > 0:
                self.add_url_entry(url.strip(), int(interval_str), save=False)

    def save_to_file(self) -> None:
        """Сохранение текущего списка URL и интервалов в txt."""
        lines = [f"{data['url']},{data['interval']}" for data in self.monitors.values()]
        DATA_FILE.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "add-btn":
            self.handle_add()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        """Позволяет добавлять запись по нажатию Enter в любом из полей ввода."""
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

        if not interval_str.isdigit() or int(interval_str) <= 0:
            self.notify("Интервал должен быть положительным числом", severity="error")
            return

        self.add_url_entry(url, int(interval_str), save=True)
        url_input.value = ""
        interval_input.value = ""
        url_input.focus()

    def add_url_entry(self, url: str, interval: int, save: bool = True) -> None:
        """Добавляет строку в таблицу, сохраняет и запускает задачу проверки."""
        table = self.query_one("#urls-table", DataTable)
        row_key = table.add_row(url, str(interval), "Ожидание...", "-", "-")

        task = asyncio.create_task(self.monitor_loop(row_key, url, interval))
        self.monitors[row_key] = {
            "url": url,
            "interval": interval,
            "task": task,
        }

        if save:
            self.save_to_file()

    async def monitor_loop(self, row_key, url: str, interval: int) -> None:
        """Фоновый цикл периодической проверки URL."""
        table = self.query_one("#urls-table", DataTable)

        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            while True:
                try:
                    response = await client.get(url)
                    status = "OK" if response.is_success else "Ошибка"
                    code = str(response.status_code)
                except httpx.RequestError as exc:
                    status = f"Сбой ({type(exc).__name__})"
                    code = "ERR"
                except asyncio.CancelledError:
                    # Корректный выход при удалении строки или закрытии приложения
                    break
                except Exception as exc:
                    status = f"Ошибка: {exc}"
                    code = "ERR"

                now_str = datetime.now().strftime("%H:%M:%S")

                # Проверяем, не была ли строка удалена пока шёл HTTP-запрос
                if row_key not in self.monitors:
                    break

                table.update_cell(row_key, "status", status)
                table.update_cell(row_key, "code", code)
                table.update_cell(row_key, "checked", now_str)

                try:
                    await asyncio.sleep(interval)
                except asyncio.CancelledError:
                    break

    def action_delete_row(self) -> None:
        """Удаление выбранной строки по клавише d."""
        table = self.query_one("#urls-table", DataTable)
        if table.row_count == 0:
            return

        # Получаем RowKey текущей выделенной курсором строки
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)

        if row_key in self.monitors:
            monitor_data = self.monitors.pop(row_key)
            monitor_data["task"].cancel()
            table.remove_row(row_key)
            self.save_to_file()
            self.notify(f"Удалено: {monitor_data['url']}")

    async def on_unmount(self) -> None:
        """Отменяем все фоновые задачи при выходе."""
        for data in self.monitors.values():
            data["task"].cancel()

def main():
    app = URLMonitorApp()
    app.run()

if __name__ == "__main__":
    main()