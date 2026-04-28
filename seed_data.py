from database import init_db, Session, District, Microdistrict


districts_data = {
    "Центральный": ["Старый аэродром", "Мельников луг", "16", "17", "Приозёрный", "18", "19", "Клёнковский", "20",
                    "20а", "21", "22", "Старая Волотова", "Набережный"],
    "Советский": ["Любенский", "5", "5а", "Западный", "45", "Молодёжный", "50", "Речицкий", "51", "Солнечный", "52",
                  "Давыдовка", "53", "Шведская горка", "59", "Монастырёк", "Спутник Мира", "Фестивальный",
                  "Медгородок"],
    "Железнодорожный": ["Волотова", "11", "12", "13", "Сельмаш", "Костюковка", "Красный Октябрь", "Новая Жизнь",
                        "Прудок", "Старая Мильча", "Новая Мильча", "Нижнее Брилёво"],
    "Новобелицкий": ["15", "35", "Хутор", "94", "96", "Кристалл", "97", "Южный", "104", "Чапаево", "Якубовка",
                     "Романовичи", "Мостище", "Химы"],
}

def seed():
    init_db()
    session = Session()

    # Check if data already exists
    if session.query(District).first():
        print("Database already seeded.")
        session.close()
        return

    for district_name, microdistricts in districts_data.items():
        district = District(name=district_name)
        session.add(district)
        session.flush() # to get district.id

        for micro_name in microdistricts:
            micro = Microdistrict(name=micro_name, district_id=district.id)
            session.add(micro)
    
    session.commit()
    print("Database seeded successfully.")
    session.close()

if __name__ == "__main__":
    seed()
