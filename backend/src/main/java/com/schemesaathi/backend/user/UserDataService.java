package com.schemesaathi.backend.user;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import com.schemesaathi.backend.log.QueryLogRepository;
import com.schemesaathi.backend.log.UserRef;

/**
 * Deletes everything the database holds about one user, for /delete.
 *
 * <p>When you add a table with user data, delete from it here, or give it a foreign key to {@code app_user} with
 * ON DELETE CASCADE. {@code DeleteFlowIT} fails if a table is forgotten.
 */
@Service
public class UserDataService {

	private final UserRepository users;
	private final QueryLogRepository queryLog;
	private final UserRef userRef;

	public UserDataService(UserRepository users, QueryLogRepository queryLog, UserRef userRef) {
		this.users = users;
		this.queryLog = queryLog;
		this.userRef = userRef;
	}

	/**
	 * Both deletes happen, or neither does. Without the transaction, a crash in between could leave the questions
	 * behind after the user is gone. Deleting a user who has no data is fine and does nothing.
	 */
	@Transactional
	public void deleteEverything(long userId) {
		queryLog.deleteAllOf(userRef.of(userId));
		users.delete(userId);
	}
}
