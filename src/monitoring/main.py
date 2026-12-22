from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, DataTable, Footer, Header, Input


class UrlMonitorApp(App):
    """Основной UI приложения для мониторинга URL."""

    # Стили для аккуратного расположения элементов в верхней панели
    CSS = """
    #controls {
        height: auto;
        padding: 1;
        background: $panel;
        align: left middle;
    }

    #url_input {
        width: 3fr;
        margin-right: 1;
    }

    #interval_input {
        width: 1fr;
        margin-right: 1;
    }

    #add_btn {
        width: auto;
    }

    DataTable {
        height: 1fr;
    }
    """

    # Горячие клавиши: при нажатии 'q' вызывается встроенное действие quit
    BINDINGS = [
        ("q", "quit", "Выход"),
    ]

    def compose(self) -> ComposeResult:
        """Создание и компоновка виджетов."""
        yield Header()

        # Панель управления: два поля ввода и кнопка в одну строку
        with Horizontal(id="controls"):
            yield Input(placeholder="Введите URL (например, https://example.com)", id="url_input")
            yield Input(placeholder="Интервал (сек)", id="interval_input")
            yield Button("Добавить", variant="primary", id="add_btn")

        # Таблица для отображения статусов
        yield DataTable(id="urls_table")

        # Нижняя панель с подсказками горячих клавиш (отобразит 'q Выход')
        yield Footer()

    def on_mount(self) -> None:
        """Настройка таблицы при запуске приложения."""
        self.title = "Мониторинг доступности URL"

        table = self.query_one(DataTable)
        table.cursor_type = "row"  # Выделение всей строки при навигации
        table.zebra_stripes = True  # Чередование цвета строк для читаемости

        # Добавление колонок
        table.add_columns(
            "URL",
            "Интервал проверки",
            "Статус",
            "Код ответа",
            "Время последней проверки",
        )
        table.focus()
        # Тестовые данные для наглядности верстки (можно удалить)
        table.add_row("https://example.com", "60 сек", "Ожидание", "-", "-")
        table.add_row("https://google.com", "30 сек", "ОК", "200", "14:30:05")


def main() -> None:
    app = UrlMonitorApp()
    app.run()


if __name__ == "__main__":
    main()
