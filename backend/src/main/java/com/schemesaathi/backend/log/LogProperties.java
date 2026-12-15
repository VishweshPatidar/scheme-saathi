package com.schemesaathi.backend.log;

import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.boot.context.properties.bind.DefaultValue;

/**
 * @param hmacSecret    LOG_HMAC_SECRET: the key for {@link UserRef}. Changing it later breaks the link to old rows,
 *                      so /delete could no longer find them.
 * @param retentionDays QUERY_LOG_RETENTION_DAYS: questions and answers older than this are deleted. The consent text
 *                      shows this number, so making it longer means asking users again.
 */
@ConfigurationProperties("saathi.log")
public record LogProperties(@DefaultValue("") String hmacSecret, @DefaultValue("90") int retentionDays) {

	public LogProperties {
		if (retentionDays < 1) { // 0 or less would delete every row, even today's
			throw new IllegalArgumentException("QUERY_LOG_RETENTION_DAYS must be at least 1");
		}
	}

	@Override
	public String toString() {
		return "LogProperties[hmacSecret=***, retentionDays=" + retentionDays + "]";
	}
}
