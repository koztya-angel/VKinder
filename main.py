import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.exceptions import ApiError
from random import randrange
import json
import os
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple, Union
from config import GROUP_TOKEN, USER_TOKEN, GROUP_ID


class VKUser:
    def __init__(
            self,
            id: int,
            first_name: str,
            last_name: str,
            sex: Optional[int] = None,
            bdate: Optional[str] = None,
            city_id: Optional[int] = None):
        self.id = id
        self.first_name = first_name
        self.last_name = last_name
        self.sex = sex
        self.bdate = bdate
        self.city_id = city_id

    @property
    def profile_url(self) -> str:
        return f"https://vk.com/id{self.id}"

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class GroupClient:
    def __init__(self, group_token: str):
        self.vk_session = vk_api.VkApi(token=group_token)
        self.vk = self.vk_session.get_api()
        self.longpoll = VkBotLongPoll(self.vk_session, GROUP_ID)

    def send_message(
            self,
            user_id: int,
            message: str,
            attachment: list = None):
        self.vk.messages.send(
            user_id=user_id,
            message=message,
            random_id=randrange(10 ** 7),
            attachment=','.join(attachment) if attachment else None
        )

    def listen(self):
        return self.longpoll.listen()

    @property
    def event_types(self):
        return VkBotEventType


class UserClient:
    def __init__(self, user_token: str):
        self.vk = vk_api.VkApi(token=user_token).get_api()

    def get_user_info(self, user_id: int) -> Optional[VKUser]:
        try:
            response = self.vk.users.get(
                user_ids=user_id, fields='sex, bdate, city')
            if not response:
                return None
            data = response[0]
            return VKUser(
                id=data['id'],
                first_name=data['first_name'],
                last_name=data['last_name'],
                sex=data.get('sex'),
                bdate=data.get('bdate'),
                city_id=data.get(
                    'city',
                    {}).get('id') if data.get('city') else None)
        except ApiError as e:
            print(f"[UserClient] API ошибка при получении данных: {e}")
        except (KeyError, TypeError, ValueError) as e:
            print(f"[UserClient] Ошибка разбора данных пользователя: {e}")
        return None

    def search_users(
            self,
            age_from: int,
            age_to: int,
            sex: int,
            city_id: int,
            offset: int = 0) -> List[VKUser]:
        try:
            response = self.vk.users.search(
                age_from=age_from,
                age_to=age_to,
                sex=sex,
                city=city_id,
                has_photo=1,
                count=20,
                offset=offset,
                fields='first_name,last_name'
            )
            items = response.get('items', [])
            users = []
            for item in items:
                if not item.get('is_closed', False):
                    users.append(
                        VKUser(
                            id=item['id'],
                            first_name=item['first_name'],
                            last_name=item['last_name']))
            return users
        except ApiError as e:
            print(f"[UserClient] API ошибка при поиске: {e}")
        except (KeyError, TypeError, ValueError) as e:
            print(f"[UserClient] Ошибка обработки результатов поиска: {e}")
        return []

    def get_top_photos(self, owner_id: int, count: int = 3) -> List[str]:
        try:
            photos = self.vk.photos.get(
                owner_id=owner_id,
                album_id='profile',
                extended=1,
                count=1000
            )['items']
            photos.sort(
                key=lambda x: x.get(
                    'likes',
                    {}).get(
                    'count',
                    0),
                reverse=True)
            top = photos[:count]
            return [f"photo{p['owner_id']}_{p['id']}" for p in top]
        except ApiError as e:
            print(f"[UserClient] API ошибка при загрузке фото: {e}")
        except (KeyError, TypeError, ValueError) as e:
            print(f"[UserClient] Ошибка обработки фото: {e}")
        return []


FAVORITES_FILE = 'favorites.json'


class FavoritesStorage:
    def _load_raw(self) -> List[Dict[Any, Any]]:
        if not os.path.exists(FAVORITES_FILE):
            self._save_raw([])
            return []
        try:
            with open(FAVORITES_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return []

    def _save_raw(self, data: List[Dict[Any, Any]]) -> None:
        with open(FAVORITES_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    def add(self, user_data: Dict[str, Any]) -> None:
        data = self._load_raw()
        user_data['added_at'] = datetime.now().isoformat()
        data.append(user_data)
        self._save_raw(data)

    def get_all(self) -> List[Dict[str, Any]]:
        return self._load_raw()


MessageResponse = Union[str, Tuple[str, List[str]]]


class MessageHandler:
    def __init__(
            self,
            user_client: UserClient,
            favorites_storage: FavoritesStorage):
        self.user_client = user_client
        self.favorites_storage = favorites_storage
        self.user_sessions = {}

    def handle_start(self) -> str:
        return "Привет! Я бот для знакомств ❤️\nНапишите «поиск», чтобы найти людей."

    def handle_search(self, user_id: int) -> MessageResponse:
        user_info = self.user_client.get_user_info(user_id)
        if not user_info:
            return "Не удалось получить ваши данные."

        my_sex = user_info.sex
        search_sex = 2 if my_sex == 1 else (1 if my_sex == 2 else 0)

        age = None
        if user_info.bdate and len(user_info.bdate.split('.')) == 3:
            birth_year = int(user_info.bdate.split('.')[-1])
            current_year = datetime.now().year
            age = current_year - birth_year

        age_from = max(18, age - 5) if age else 18
        age_to = min(60, age + 5) if age else 60
        city_id = user_info.city_id or 1

        candidates = self.user_client.search_users(
            age_from, age_to, search_sex, city_id)
        if not candidates:
            return "❌ Не удалось найти подходящих кандидатов."

        self.user_sessions[user_id] = {'candidates': candidates, 'index': 0}
        return self._show_candidate(user_id)

    def handle_next(self, user_id: int) -> MessageResponse:
        if user_id not in self.user_sessions:
            return "Сначала начните поиск (напишите «поиск»)."
        session = self.user_sessions[user_id]
        session['index'] += 1
        if session['index'] >= len(session['candidates']):
            return "Больше кандидатов нет. Напишите «поиск», чтобы начать заново."
        return self._show_candidate(user_id)

    def handle_add_favorite(self, user_id: int) -> str:
        session = self.user_sessions.get(user_id)
        if not session or session['index'] >= len(session['candidates']):
            return "Нет активного кандидата."

        candidate = session['candidates'][session['index']]
        photos = self.user_client.get_top_photos(candidate.id)

        fav_data = {
            'id': candidate.id,
            'first_name': candidate.first_name,
            'last_name': candidate.last_name,
            'photos': photos,
            'profile_url': candidate.profile_url
        }
        self.favorites_storage.add(fav_data)
        return "✅ Добавлено в избранное!"

    def handle_show_favorites(self) -> List[Union[str, Tuple[str, List[str]]]]:
        favorites = self.favorites_storage.get_all()
        if not favorites:
            return ["Ваш список избранного пуст."]
        messages = [f"❤️ Ваши избранные ({len(favorites)}):"]
        for fav in favorites:
            msg = f"{
                fav['first_name']} {
                fav['last_name']}\n{
                fav['profile_url']}"
            messages.append((msg, fav.get('photos', [])))
        messages.append(("Конец списка.", []))
        return messages

    def _show_candidate(self, user_id: int) -> Tuple[str, List[str]]:
        session = self.user_sessions[user_id]
        candidate = session['candidates'][session['index']]
        photos = self.user_client.get_top_photos(candidate.id)
        message = f"{candidate.full_name}\n{candidate.profile_url}"
        return (message, photos)


def main():
    group_client = GroupClient(GROUP_TOKEN)
    user_client = UserClient(USER_TOKEN)
    favorites_storage = FavoritesStorage()
    message_handler = MessageHandler(user_client, favorites_storage)

    print(f"✅ Бот запущен от имени группы: https://vk.com/club{GROUP_ID}")
    print("Ожидаю сообщений...")

    for event in group_client.listen():
        if event.type == group_client.event_types.MESSAGE_NEW and event.from_user:
            user_id = event.obj.message['from_id']
            text = event.obj.message.get('text', '').strip().lower()

            if text in ["привет", "начать", "start", "хай"]:
                msg = message_handler.handle_start()
                group_client.send_message(user_id, msg)

            elif text == "поиск":
                response = message_handler.handle_search(user_id)
                if isinstance(response, str):
                    group_client.send_message(user_id, response)
                else:
                    message, photos = response
                    group_client.send_message(user_id, message, photos)

            elif text == "следующий":
                response = message_handler.handle_next(user_id)
                if isinstance(response, str):
                    group_client.send_message(user_id, response)
                else:
                    message, photos = response
                    group_client.send_message(user_id, message, photos)

            elif text == "в избранное":
                msg = message_handler.handle_add_favorite(user_id)
                group_client.send_message(user_id, msg)

            elif text == "избранное":
                messages = message_handler.handle_show_favorites()
                for item in messages:
                    if isinstance(item, str):
                        group_client.send_message(user_id, item)
                    else:
                        msg, photos = item
                        group_client.send_message(user_id, msg, photos)

            else:
                help_msg = (
                    "Не понял. Доступные команды:\n"
                    "• «поиск» — начать поиск\n"
                    "• «следующий» — следующий человек\n"
                    "• «в избранное» — сохранить текущего\n"
                    "• «избранное» — показать сохранённых"
                )
                group_client.send_message(user_id, help_msg)
