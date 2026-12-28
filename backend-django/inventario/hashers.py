from django.contrib.auth.hashers import Argon2PasswordHasher


class LightArgon2PasswordHasher(Argon2PasswordHasher):
    """Argon2id with the minimum cost that OWASP recommends (19 MiB, 2 iterations, 1 thread).

    With Render's free CPU (0.1), checking a password takes about 0.2 seconds. Django's default
    hashers, including its own Argon2 settings, take about 2.
    """

    time_cost = 2
    memory_cost = 19 * 1024  # KiB
    parallelism = 1
