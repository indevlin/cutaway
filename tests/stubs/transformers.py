'''Stands in for the model that writes down what is said.'''


def pipeline(task, *, model, device, dtype):
    assert (task, model, device, dtype) == ('automatic-speech-recognition', 'openai/whisper-large-v3-turbo', 'cpu', 'float32')

    def listen(given):
        assert given['sampling_rate'] == 16000
        return {'text': f' {len(given["raw"]) // 16000} seconds of words. '}

    return listen
