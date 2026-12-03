import re
from datetime import date

from selenium import webdriver
from selenium.common.exceptions import NoSuchElementException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BOOKING_URL = "https://srv-gg.ru/booking"
ADD_BOOKING = '//*[@id="root"]/div/div[1]/div/div[2]/div/div/a'
TRANSPORT = '//*[@id="root"]/div/div[1]/div/div/div/div/div[1]/div[1]/div[1]/div/div[2]'
CONTINUE = "//button[normalize-space()='Продолжить']"
MONTHS = (
    ("январь", "января", "january"), ("февраль", "февраля", "february"),
    ("март", "марта", "march"), ("апрель", "апреля", "april"),
    ("май", "мая", "may"), ("июнь", "июня", "june"),
    ("июль", "июля", "july"), ("август", "августа", "august"),
    ("сентябрь", "сентября", "september"), ("октябрь", "октября", "october"),
    ("ноябрь", "ноября", "november"), ("декабрь", "декабря", "december"),
)


def calendar_date(header: str, day: str) -> date:
    """Use the calendar's displayed month/year, never infer them from today."""
    words = re.findall(r"[^\W\d_]+|\d+", header.lower())
    year = next((int(word) for word in words if word.isdigit() and len(word) == 4), None)
    month = next((index for index, names in enumerate(MONTHS, 1)
                  if any(name in words for name in names)), None)
    if year is None or month is None:
        raise ValueError("Не удалось определить месяц и год календаря")
    return date(year, month, int(day))


class BookingClient:
    def __init__(self, config):
        self.config = config
        self.driver = None

    def open(self):
        options = Options()
        if self.config.headless:
            options.add_argument("--headless=new")
        options.add_argument("--window-size=1440,1000")
        service = Service(self.config.chromedriver_path) if self.config.chromedriver_path else Service()
        self.driver = webdriver.Chrome(service=service, options=options)
        self.driver.set_page_load_timeout(60)

    def close(self):
        if self.driver is not None:
            try:
                self.driver.quit()
            finally:
                self.driver = None

    def click(self, xpath):
        element = WebDriverWait(self.driver, 30).until(EC.element_to_be_clickable((By.XPATH, xpath)))
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", element)
        element.click()

    def navigate(self):
        # Reopen the wizard on each check so the server supplies fresh availability.
        self.driver.get(BOOKING_URL)
        WebDriverWait(self.driver, 30).until(
            lambda driver: driver.find_elements(By.ID, "username") or
            driver.find_elements(By.XPATH, ADD_BOOKING)
        )
        if self.driver.find_elements(By.ID, "username"):
            self.driver.find_element(By.ID, "username").send_keys(self.config.booking_email)
            self.driver.find_element(By.ID, "password").send_keys(self.config.booking_password)
            self.click('//*[@id="kc-login"]')
        self.click(ADD_BOOKING)
        self.click(TRANSPORT)
        self.click('//*[@id="react-select-6-listbox"]//*[@role="option"][1]')
        self.click(CONTINUE)
        self.click("//label[contains(., 'Совпадает с контактными данными профиля')]")
        self.click(CONTINUE)
        self.click('//*[@id="react-select-8-placeholder"]')
        self.click('//*[@id="react-select-8-listbox"]//*[@role="option"][1]')
        self.click(CONTINUE)
        self.click("//label[contains(., 'Ознакомлен')]")
        self.click(CONTINUE)

    def available_dates(self):
        self.navigate()
        WebDriverWait(self.driver, 30).until(
            EC.visibility_of_element_located((By.CSS_SELECTOR, ".react-datepicker__month-container"))
        )
        dates = set()
        for container in self.driver.find_elements(By.CSS_SELECTOR, ".react-datepicker__month-container"):
            if not container.is_displayed():
                continue
            try:
                header = container.find_element(By.CSS_SELECTOR, ".react-datepicker__current-month").text
            except NoSuchElementException:
                raise ValueError("Изменилась структура заголовка календаря") from None
            calendar_date(header, "1")
            for day in container.find_elements(By.CSS_SELECTOR, ".react-datepicker__day"):
                classes = (day.get_attribute("class") or "").split()
                if ("react-datepicker__day--disabled" in classes or
                        "react-datepicker__day--outside-month" in classes or
                        day.get_attribute("aria-disabled") == "true" or not day.is_displayed()):
                    continue
                dates.add(calendar_date(header, day.text))
        return tuple(sorted(dates))
