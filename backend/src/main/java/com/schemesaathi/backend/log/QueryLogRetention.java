package com.schemesaathi.backend.log;

import java.util.concurrent.TimeUnit;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;

/**
 * Deletes old {@code query_log} rows, as the consent text promises ("deleted after 90 days").
 *
 * <p>Runs one minute after the start and then every 24 hours, not at a fixed time such as 3 AM: the bot runs on a
 * laptop that is often off at night, and a missed fixed time is not made up for later. If a run fails (database
 * down), Spring logs the error and the next run deletes the rows.
 */
@Configuration
@EnableScheduling
public class QueryLogRetention {

	private static final Logger log = LoggerFactory.getLogger(QueryLogRetention.class);

	private final QueryLogRepository queryLog;
	private final LogProperties props;

	public QueryLogRetention(QueryLogRepository queryLog, LogProperties props) {
		this.queryLog = queryLog;
		this.props = props;
	}

	@Scheduled(initialDelay = 1, fixedDelay = 24 * 60, timeUnit = TimeUnit.MINUTES)
	public void deleteOldRows() {
		int deleted = queryLog.deleteOlderThanDays(props.retentionDays());
		log.info("query_log.retention deleted={} older_than_days={}", deleted, props.retentionDays());
	}
}
