from django import forms


class ReportFilterForm(forms.Form):

    date_from = forms.DateField(
        required=False,
        label='من تاريخ',
        widget=forms.DateInput(
            attrs={
                'class': 'form-control',
                'type': 'date',
            }
        )
    )

    date_to = forms.DateField(
        required=False,
        label='إلى تاريخ',
        widget=forms.DateInput(
            attrs={
                'class': 'form-control',
                'type': 'date',
            }
        )
    )

    def clean(self):

        cleaned_data = super().clean()

        date_from = cleaned_data.get('date_from')
        date_to = cleaned_data.get('date_to')

        if date_from and date_to:

            if date_from > date_to:

                raise forms.ValidationError(
                    'تاريخ البداية يجب أن يكون قبل تاريخ النهاية.'
                )

        return cleaned_data