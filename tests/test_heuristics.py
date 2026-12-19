import pytest

from spamfilter.heuristics import load_config, name_is_random, score_message

CFG = load_config()


def score(name, text, username=False, photo=False, first=True):
    return score_message(name, text, has_username=username, has_photo=photo,
                         is_first_message=first, config=CFG)


def test_example_random_name_howdy():
    v = score("Qx7vTr Pz9Kw", "✨ Howdy, happy to see you!")
    assert v.is_spam, v
    assert "random_name" in v.reasons


def test_example_convenient_time():
    v = score("layla", "A quick message 😊 from me. Is this 🌈 a convenient time?")
    assert v.is_spam, v


def test_convenient_time_even_with_username_and_photo():
    v = score("layla", "A quick message 😊 from me. Is this 🌈 a convenient time?",
              username=True, photo=True)
    assert v.is_spam, v


@pytest.mark.parametrize("name", ["Qx7vTr Pz9Kw", "xQ9pLm", "sZkqT", "Ab12Cd"])
def test_random_names(name):
    assert name_is_random(name)


@pytest.mark.parametrize("name", ["layla", "John Smith", "McDonald", "Anna-Maria", "José García", "Li", "Mom", "O'Brien"])
def test_normal_names(name):
    assert not name_is_random(name)


def test_normal_message_not_spam():
    v = score("Mike Johnson", "Hi, this is Mike from the dentist confirming your appointment tomorrow at 3pm.",
              username=True, photo=True)
    assert not v.is_spam, v


def test_plain_stranger_without_photo_not_spam():
    v = score("Sam", "Hey, I found your wallet at the gym, want me to drop it off?")
    assert not v.is_spam, v


# Real misses (paraphrased, names invented).
def test_drop_a_line():
    v = score("SilkenDawn", "Thought I’d drop a line and connect", username=False, photo=True)
    assert v.is_spam, v


def test_sup_whats_going_on():
    v = score("Belqorin", "Sup! 😁 What's going on?", username=True, photo=True)
    assert v.is_spam, v


def test_real_stranger_long_question_not_spam():
    v = score("Mike", "Hi there, I think you left your blue jacket at the meetup last night, want me to hold onto it for you?",
              username=True, photo=True)
    assert not v.is_spam, v


# More real misses (paraphrased, names invented).
def test_free_to_meet():
    assert score("Rita", "Free to meet?😬").is_spam


def test_keyboard_junk():
    assert score("Dana Whitfield", "]p1🤽5k7^-", photo=True).is_spam


def test_short_real_message_with_model_number_not_spam():
    assert not score("Dave", "Is the iPhone15 still for sale?", username=True, photo=True).is_spam


def test_edited_into_dial_your_phone():
    assert score("Dana Whitfield", "Just wondering, Can I dial your phone shortly?💁", photo=True).is_spam


# More real misses (paraphrased, names invented).
def test_bare_hello():
    assert score("Greta Hollis", "Hello").is_spam


def test_salutations():
    assert score("Oriventha", "Salutations! Doing 😁 okay?", photo=True).is_spam


def test_fancy_name_wrong_person():
    assert score("🌸 𝓢𝓾𝓷𝓷𝔂 𝓡𝓸𝓼𝓮 🤍", "Hello, Are you Kevin", photo=True).is_spam


def test_wrong_person_plain_name_no_fancy():
    assert score("Lena", "Hi, is this Brian?").is_spam


def test_real_stranger_hello_with_photo_and_username_not_spam():
    assert not score("Tom", "Hello", username=True, photo=True).is_spam


def test_real_stranger_hello_with_photo_not_spam():
    #: every bare "Hi"/"Hello" from a no-username stranger so far was spam,
    # so a stranger with a photo but no @username saying only "Hello" now counts as spam.
    assert score("Tom", "Hello", photo=True).is_spam


def test_question_about_item_not_wrong_person():
    assert not score("Dave", "Hello, is this still available?", photo=True).is_spam


# More real misses (paraphrased, names invented).
def test_just_a_note():
    assert score("Wendy Cho", "Just a note from me. 🪴 Is everything going well?").is_spam


def test_any_unlisted_emoji_counts():
    v = score("Kim", "Hey 🪴", username=True, photo=True)
    assert "emojis=🪴" in v.reasons


def test_saved_contacts_stock_market():
    assert score("🐚Laura🪞", "I noticed your number in my saved contacts. Did we talk about the stock market?", photo=True).is_spam


def test_hello_hello():
    assert score("Mara B 🎧", "Hello hello", photo=True).is_spam


def test_bare_hi_with_photo():
    assert score("Nina Morales", "Hi", photo=True).is_spam


def test_calls_filtered():
    assert score("Vikram", "My repeated calls get filtered since you removed my contact.").is_spam


def test_liked_profiles():
    assert score("Sana", "Hi, maybe we shouldn’t only like each other’s profiles ❤️.").is_spam


def test_trouble_together():
    # Slipped through at score 2: flirty opener, no greeting, no emoji, has a photo.
    v = score_message("Yolanda Bravo", "I have a feeling we'd get into trouble together.",
                      has_username=False, has_photo=True, is_first_message=True, config=CFG)
    assert v.is_spam, v


def test_stranger_delivery_date_not_spam():
    v = score_message("Tom Reyes", "Can we set a date for the couch delivery?",
                      has_username=False, has_photo=True, is_first_message=True, config=CFG)
    assert not v.is_spam, v


def test_how_old():
    v = score_message("Amira", "Would you mind if I ask how old you are?",
                      has_username=False, has_photo=True, is_first_message=True, config=CFG)
    assert v.is_spam, v


COMPLIMENT = "You’re 😍 not just 😍 good-looking. Your discipline makes you look very calm."


def test_mid_sentence_compliment():
    # Slipped through at score 3: compliment with emojis dropped mid-sentence, has a photo.
    assert score("Arjun Tandon", COMPLIMENT, photo=True).is_spam


def test_mid_sentence_emojis_enough_without_phrases():
    v = score_message("Arjun Tandon", COMPLIMENT, has_username=False, has_photo=True,
                      is_first_message=True, config={**CFG, "phrases": []})
    assert v.is_spam and "mid_emoji=2" in v.reasons, v


def test_real_strangers_with_emoji_not_spam():
    for text in ("Hey 😂 it's Dave from work, got a new phone",
                 "Hi, it's Maria from next door. Your package came to us 📦",
                 "Is the couch still available? Thanks! 😊",
                 "This is Mike, the plumber 👍 I can come by at 3 tomorrow",
                 "The truck you listed looks great 👍 can I see it Saturday?"):
        v = score("Dave Miller", text, photo=True)
        assert not v.is_spam, (text, v)
