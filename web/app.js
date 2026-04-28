const districtsData = {
    "Центральный": ["Старый аэродром", "Мельников луг", "16", "17", "Приозёрный", "18", "19", "Клёнковский", "20", "20а", "21", "22", "Старая Волотова", "Набережный"],
    "Советский": ["Любенский", "5", "5а", "Западный", "45", "Молодёжный", "50", "Речицкий", "51", "Солнечный", "52", "Давыдовка", "53", "Шведская горка", "59", "Монастырёк", "Спутник Мира", "Фестивальный", "Медгородок"],
    "Железнодорожный": ["Волотова", "11", "12", "13", "Сельмаш", "Костюковка", "Красный Октябрь", "Новая Жизнь", "Прудок", "Старая Мильча", "Новая Мильча", "Нижнее Брилёво"],
    "Новобелицкий": ["15", "35", "Хутор", "94", "96", "Кристалл", "97", "Южный", "104", "Чапаево", "Якубовка", "Романовичи", "Мостище", "Химы"],
};

const districtSelect = document.getElementById('districtSelect');
const microdistrictSelect = document.getElementById('microdistrictSelect');
const reasonText = document.getElementById('reasonText');
const sendAlertButton = document.getElementById('sendAlertButton');
const employeeIdInput = document.getElementById('employeeIdInput');
const addEmployeeButton = document.getElementById('addEmployeeButton');
const statusMessage = document.getElementById('statusMessage');

if (window.Telegram && window.Telegram.WebApp) {
    const WebApp = window.Telegram.WebApp;
    WebApp.ready();
    WebApp.expand();

    function populateDistricts() {
        for (const district in districtsData) {
            const option = document.createElement('option');
            option.value = district;
            option.textContent = district;
            districtSelect.appendChild(option);
        }
        const otherOption = document.createElement('option');
        otherOption.value = "Other";
        otherOption.textContent = "Другой";
        districtSelect.appendChild(otherOption);
    }

    function populateMicrodistricts(selectedDistrict) {
        microdistrictSelect.innerHTML = '<option value="">-- Выберите микрорайон --</option>';
        if (selectedDistrict && districtsData[selectedDistrict]) {
            districtsData[selectedDistrict].forEach(microdistrict => {
                const option = document.createElement('option');
                option.value = microdistrict;
                option.textContent = microdistrict;
                microdistrictSelect.appendChild(option);
            });
        }
    }

    districtSelect.addEventListener('change', (event) => {
        const selectedDistrict = event.target.value;
        if (selectedDistrict === "Other") {
            microdistrictSelect.innerHTML = '<option value="">-- Не требуется --</option>';
            microdistrictSelect.disabled = true;

            reasonText.placeholder = "Введите название микрорайона и причину (напр: 'ул. Ленина, 10 - Плановые работы')";
        } else {
            microdistrictSelect.disabled = false;
            populateMicrodistricts(selectedDistrict);
            reasonText.placeholder = "Опишите причину";
        }
    });

    sendAlertButton.addEventListener('click', () => {
        const selectedDistrict = districtSelect.value;
        const selectedMicrodistrict = microdistrictSelect.value;
        const reason = reasonText.value.trim();

        if (!selectedDistrict) {
            showStatus('Пожалуйста, выберите район.', 'error');
            return;
        }

        if (selectedDistrict === "Other") {
            if (!reason) {
                showStatus('Пожалуйста, введите название микрорайона и причину отключения.', 'error');
                return;
            }
            const data = {
                type: 'send_alert',
                district: 'Other',
                microdistrict: reason,
                reason: null
            };
            console.log('Попытка отправить данные:', JSON.stringify(data));

            WebApp.sendData(JSON.stringify(data));
            showStatus('Оповещение отправляется...', 'info');

        } else {
            if (!selectedMicrodistrict) {
                showStatus('Пожалуйста, выберите микрорайон.', 'error');
                return;
            }
            if (!reason) {
                showStatus('Пожалуйста, опишите причину отключения.', 'error');
                return;
            }

            const data = {
                type: 'send_alert',
                district: selectedDistrict,
                microdistrict: selectedMicrodistrict,
                reason: reason
            };
            console.log('Попытка отправить данные:', JSON.stringify(data));

            WebApp.sendData(JSON.stringify(data));
            showStatus('Оповещение отправляется...', 'info');

        }


        districtSelect.value = "";
        microdistrictSelect.innerHTML = '<option value="">-- Сначала выберите район --</option>';
        microdistrictSelect.disabled = false;
        reasonText.value = "";
    });

    addEmployeeButton.addEventListener('click', () => {
        const employeeId = employeeIdInput.value.trim();
        if (!employeeId || isNaN(employeeId)) {
            showStatus('Пожалуйста, введите корректный Telegram ID сотрудника.', 'error');
            return;
        }

        const data = {
            type: 'add_employee',
            employee_id: employeeId
        };
        console.log('Попытка отправить данные:', JSON.stringify(data));

        WebApp.sendData(JSON.stringify(data));
        showStatus('Запрос на добавление сотрудника отправляется...', 'info');
        employeeIdInput.value = "";
    });

    function showStatus(message, type = 'info') {
        statusMessage.textContent = message;
        statusMessage.style.color = type === 'error' ? 'red' : WebApp.themeParams.text_color;
        setTimeout(() => {
            statusMessage.textContent = '';
        }, 5000);
    }

    populateDistricts();

} else {
    alert("False")

    document.body.innerHTML = '<h1>Это приложение работает только внутри Telegram.</h1>';
}