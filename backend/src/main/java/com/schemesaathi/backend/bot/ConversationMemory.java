package com.schemesaathi.backend.bot;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import com.schemesaathi.backend.rag.Turn;

/**
 * The last few questions and answers of each user, so a follow-up such as "इसके लिए कौन से डाक्यूमेंट्स चाहिए?" knows
 * which scheme "इसके" means.
 *
 * <p>Kept in memory only, never written to disk. The consent text says questions are saved with a code instead of
 * the Telegram id; storing them by Telegram id in the database would break that promise. The price: after a restart
 * the bot has forgotten the conversation, and the next question is simply treated as a new one.
 *
 * <p>Java's {@link ConcurrentHashMap} is enough here: one backend runs (Telegram allows one poller per bot) and the
 * beta has fewer than 25 users, so this holds at most a few hundred short strings.
 */
@Component
public class ConversationMemory {

	/** 3 questions and their 3 answers. Same limit as rag-service (MAX_HISTORY_MESSAGES). */
	static final int MAX_MESSAGES = 6;

	private record Conversation(List<Turn> turns, Instant lastUsed) {
	}

	private final Map<Long, Conversation> conversations = new ConcurrentHashMap<>();
	private final Duration ttl;
	private final Clock clock;

	@Autowired
	public ConversationMemory(@Value("${saathi.session.ttl:30m}") Duration ttl) {
		this(ttl, Clock.systemUTC());
	}

	/** A fake clock lets tests jump 31 minutes ahead without waiting. */
	ConversationMemory(Duration ttl, Clock clock) {
		this.ttl = ttl;
		this.clock = clock;
	}

	/** The recent turns, oldest first; empty if there are none or the last one is older than the time limit. */
	public List<Turn> history(long userId) {
		Conversation c = conversations.get(userId);
		if (c == null) {
			return List.of();
		}
		if (isExpired(c)) {
			conversations.remove(userId, c);
			return List.of();
		}
		return c.turns();
	}

	/** Adds one answered question. Only answers are worth remembering: a failed reply has nothing to follow up on. */
	public void remember(long userId, String question, String answer) {
		removeExpired(); // a quick sweep, so users who never come back don't stay in memory
		List<Turn> turns = new ArrayList<>(history(userId));
		turns.add(Turn.user(question));
		turns.add(Turn.assistant(answer));
		List<Turn> last = List.copyOf(turns.subList(Math.max(0, turns.size() - MAX_MESSAGES), turns.size()));
		conversations.put(userId, new Conversation(last, clock.instant()));
	}

	/** For /delete (S5.5). */
	public void forget(long userId) {
		conversations.remove(userId);
	}

	int size() {
		return conversations.size();
	}

	private void removeExpired() {
		conversations.values().removeIf(this::isExpired);
	}

	private boolean isExpired(Conversation c) {
		return !c.lastUsed().plus(ttl).isAfter(clock.instant());
	}
}
