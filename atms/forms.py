from django import forms

from .models import ATM


class ATMImportUploadForm(forms.Form):

    area_name = forms.CharField(
        label="Area Name",
        max_length=150,
    )

    governorate = forms.ChoiceField(
        label="Governorate",
        choices=[
            ("", "Select Governorate"),
            *ATM.GOVERNORATE_CHOICES,
        ],
    )

    uploaded_file = forms.FileField(
        label="OSM GeoJSON File",
    )

    def clean_uploaded_file(self):
        uploaded_file = self.cleaned_data["uploaded_file"]

        if not uploaded_file.name.lower().endswith(
            (".geojson", ".json")
        ):
            raise forms.ValidationError(
                "Please upload a GeoJSON or JSON file."
            )

        if uploaded_file.size > 10 * 1024 * 1024:
            raise forms.ValidationError(
                "File size must not exceed 10 MB."
            )

        return uploaded_file