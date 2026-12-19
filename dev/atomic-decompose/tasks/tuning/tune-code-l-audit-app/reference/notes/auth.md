# auth

An empty secret admitted everyone: with no X-Token header the empty token equalled the empty secret. check_token now returns False before comparing when secret is empty.
