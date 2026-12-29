from abc import ABC, abstractmethod


class BaseLoader(ABC):
    @abstractmethod
    def load_all(self, *args, **kwargs):
        raise NotImplementedError