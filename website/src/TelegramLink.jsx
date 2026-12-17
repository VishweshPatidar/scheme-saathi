import { BOT_URL } from './config.js';

export default function TelegramLink({ className }) {
  return BOT_URL
    ? <a className={className} href={BOT_URL} target="_blank" rel="noreferrer">Open in Telegram</a>
    : <a className={className} aria-disabled="true">Open in Telegram</a>;
}
