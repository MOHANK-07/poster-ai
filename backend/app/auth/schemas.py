from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Address(Input):
    email: EmailStr = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def canonical(cls, value: str) -> str:
        if not value.isascii():
            raise ValueError("Use an ASCII email address")
        return value.lower()


class Password(Input):
    password: SecretStr = Field(min_length=12, max_length=128)
    confirm_password: SecretStr = Field(max_length=128)

    @model_validator(mode="after")
    def strength(self):
        value = self.password.get_secret_value()
        if self.password != self.confirm_password or not all(
            any(test(c) for c in value)
            for test in (str.isupper, str.islower, str.isdigit)
        ):
            raise ValueError("Invalid password or confirmation")
        return self


class Registration(Address, Password):
    username: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{2,31}$")


class Login(Input):
    identifier: str = Field(min_length=1, max_length=254, pattern=r"^\S+$")
    password: SecretStr = Field(min_length=1, max_length=128)


class Challenge(Address):
    otp: str = Field(pattern=r"^[0-9]{6}$", repr=False)


class Message(BaseModel):
    message: str


class Profile(BaseModel):
    username: str
    email: EmailStr


class ChangePassword(Password):
    current_password: SecretStr = Field(min_length=1, max_length=254)
