# webhooks

seen was a mutable default argument, shared between calls, so an id from one batch silenced the same id in every later batch. Each call now starts with its own set.
