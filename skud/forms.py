from django import forms


class MySkudSearch(forms.Form):
    card = forms.CharField(
        required=False,
        label="Прокси код",
        max_length=254,
    )

    family = forms.CharField(
        required=False,
        label="Фамилия",
        max_length=254,
    )

    date_from = forms.DateTimeField(
        required=True,
        label="Дата от",
        widget=forms.TextInput(attrs={"title": "Например: 2016-04-01 00:00:00"}),
    )

    date_to = forms.DateTimeField(
        required=True,
        label="Дата по",
        widget=forms.TextInput(attrs={"title": "Например: 2016-04-01 00:00:00"}),
    )


class MySkudSearch_for_proxy(forms.Form):
    card = forms.CharField(
        required=False,
        label="Прокси",
    )

    family = forms.CharField(
        required=False,
        label="Фамилия",
    )
