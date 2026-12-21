from . import Model


class ChatterboxMultilingualTTS(Model):
    name = 'chatterbox-multilingual'

    def generate(self, text, language_id=None, **kw):
        assert language_id
        return super().generate(text, **kw)
