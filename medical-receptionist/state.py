from privacy import PrivateText
from cache_state import snapshot
from sqlalchemy.orm import defer
from sqlalchemy.orm.attributes import set_committed_value
from sqlalchemy.exc import IntegrityError
import datetime
import json
import logging

from sqlalchemy import Column, String, DateTime

from database import Base, SessionLocal

logger = logging.getLogger(__name__)


class ConversationState(Base):
    __tablename__ = "conversation_states"

    user_id = Column(String, primary_key=True, index=True)
    state = Column(String, default="GREETING")
    last_updated = Column(DateTime, default=datetime.datetime.now)
    data = Column(PrivateText("conversation_states.data"), default="{}")  # JSON string

    def __repr__(self):
        return f"<ConversationState(user_id='{self.user_id}', state='{self.state}')>"


class StateManager:
    def __init__(self, db=None):
        self.db = db if db is not None else SessionLocal()

    def get_state(self, user_id: str):
        state = (
            self.db.query(ConversationState)
            .options(defer(ConversationState.data))
            .filter(ConversationState.user_id == user_id)
            .first()
        )
        if not state:
            state = ConversationState(
                user_id=user_id, state="GREETING", data=json.dumps({"unknown_count": 0})
            )
            self.db.add(state)
            try:
                self.db.commit()
            except IntegrityError:
                self.db.rollback()
                state = self.db.get(ConversationState, user_id)
            self.db.refresh(state)
        cached = snapshot(user_id, state.last_updated)
        if cached is not None:
            set_committed_value(state, "data", cached)
        return state

    def set_state(self, user_id: str, new_state: str, data: dict = None):
        state = self.get_state(user_id)
        state.state = new_state
        state.last_updated = datetime.datetime.now()
        if data is not None:
            state.data = json.dumps(data)
        self.db.commit()
        self.db.refresh(state)
        snapshot(user_id, state.last_updated, state.data)
        return state

    def reset_state(self, user_id: str):
        state = self.get_state(user_id)
        state.state = "GREETING"
        state.last_updated = datetime.datetime.now()
        state.data = "{}"
        self.db.commit()
        self.db.refresh(state)
        snapshot(user_id, state.last_updated, state.data)
        return state

    def close(self):
        self.db.close()


if __name__ == "__main__":
    state_manager = StateManager()

    user1_id = "user123"
    user2_id = "user456"

    state1 = state_manager.get_state(user1_id)
    print(f"User {user1_id} initial state: {state1.state}")

    state_manager.set_state(user1_id, "BOOKING", {"reason": "dental checkup"})
    state1 = state_manager.get_state(user1_id)
    print(f"User {user1_id} new state: {state1.state}, Data: {state1.data}")

    state2 = state_manager.get_state(user2_id)
    print(f"User {user2_id} initial state: {state2.state}")

    state_manager.set_state(
        user1_id,
        "CONFIRM",
        {"reason": "dental checkup", "date": "2024-12-25", "time": "10:00 AM"},
    )
    state1 = state_manager.get_state(user1_id)
    print(f"User {user1_id} updated state: {state1.state}, Data: {state1.data}")

    state_manager.reset_state(user1_id)
    state1 = state_manager.get_state(user1_id)
    print(f"User {user1_id} reset state: {state1.state}, Data: {state1.data}")

    state_manager.close()
