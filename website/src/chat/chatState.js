import items from '../data/demo.json';

/** The rules of the demo chat, without any drawing. `typing` is the id of the question being answered. */
export function newChat(lang) {
  return { lang, messages: [], typing: null };
}

export function chatReducer(state, action) {
  switch (action.type) {
    case 'ask': {
      const allowed = !state.typing && questionsLeft(state).some(({ id }) => id === action.id);
      return allowed
        ? { ...state, typing: action.id, messages: [...state.messages, { from: 'user', id: action.id }] }
        : state;
    }
    case 'answer':
      return state.typing
        ? { ...state, typing: null, messages: [...state.messages, { from: 'bot', id: state.typing }] }
        : state;
    case 'restart':
      return newChat(action.lang ?? state.lang);
    default:
      throw new Error(`Unknown action: ${action.type}`);
  }
}

/** Questions in the current language that were not asked yet. */
export function questionsLeft({ lang, messages }) {
  return items.filter((item) => item.lang === lang && !messages.some(({ id }) => id === item.id));
}

export function itemById(id) {
  return items.find((item) => item.id === id);
}
