import re

from django import forms
from django.utils import timezone

from .models import Bed, Charge, Doctor, LabOrder, LabTest, Medicine, Patient, Payment, StockBatch, Vitals


class StyledFormMixin:
    """Adds Bootstrap classes to every widget so templates stay simple."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.Select, forms.SelectMultiple)):
                widget.attrs.setdefault("class", "form-select")
            elif isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-check-input")
            else:
                widget.attrs.setdefault("class", "form-control")

    def full_clean(self):
        super().full_clean()
        # Highlight invalid fields in red (Bootstrap's is-invalid style).
        for name in self.errors:
            if name in self.fields:
                widget = self.fields[name].widget
                widget.attrs["class"] = widget.attrs.get("class", "") + " is-invalid"
                widget.attrs["aria-invalid"] = "true"


class PatientForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Patient
        fields = ["full_name", "date_of_birth", "gender", "blood_group", "phone", "emergency_contact", "address"]
        widgets = {
            "date_of_birth": forms.DateInput(attrs={"type": "date"}),
            "address": forms.Textarea(attrs={"rows": 2}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off"}),
            "full_name": forms.TextInput(attrs={"autocomplete": "off"}),
        }

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Enter the patient's full name.")
        return name

    def clean_phone(self):
        phone = re.sub(r"[\s-]", "", self.cleaned_data["phone"])
        if not re.fullmatch(r"(\+91)?[6-9]\d{9}", phone):
            raise forms.ValidationError("Enter a valid 10-digit Indian mobile number.")
        return phone[-10:]

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        today = timezone.localdate()
        if dob > today:
            raise forms.ValidationError("Date of birth cannot be in the future.")
        if today.year - dob.year > 120:
            raise forms.ValidationError("Please check the date of birth.")
        return dob


class AppointmentForm(StyledFormMixin, forms.Form):
    patient = forms.ModelChoiceField(queryset=Patient.objects.all().order_by("full_name"))
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.select_related("user", "department"))
    reason = forms.CharField(max_length=200, required=False, widget=forms.TextInput(attrs={"placeholder": "e.g. Fever for 3 days"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["doctor"].label_from_instance = lambda d: f"{d} · {d.department} · Room {d.room}"


class AdmissionForm(StyledFormMixin, forms.Form):
    patient = forms.ModelChoiceField(queryset=Patient.objects.all().order_by("full_name"))
    bed = forms.ModelChoiceField(queryset=Bed.objects.none())
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.select_related("user", "department"))
    diagnosis = forms.CharField(max_length=200)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["bed"].queryset = Bed.objects.filter(status=Bed.AVAILABLE).select_related("ward")
        self.fields["bed"].label_from_instance = lambda b: f"{b} · ₹{b.ward.daily_rate:,.0f}/day"


class ChargeForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Charge
        fields = ["category", "description", "amount"]
        widgets = {"amount": forms.NumberInput(attrs={"min": "1", "step": "0.01"})}

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount


class ConsultNotesForm(StyledFormMixin, forms.Form):
    notes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Diagnosis, prescription, advice"}))


class SlotBookingForm(StyledFormMixin, forms.Form):
    patient = forms.ModelChoiceField(queryset=Patient.objects.all().order_by("full_name"))
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.select_related("user", "department"))
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    slot = forms.TimeField(widget=forms.Select(choices=[("", "Pick a doctor and date first")]),
                           label="Time slot")
    reason = forms.CharField(max_length=200, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["doctor"].label_from_instance = lambda d: f"{d} · {d.department}"
        today = timezone.localdate()
        self.fields["date"].widget.attrs.update({"min": today.isoformat()})
        self.fields["date"].initial = today
        # Keep the submitted slot selectable so a validation error doesn't lose it.
        value = self.data.get("slot") if self.is_bound else None
        if value:
            self.fields["slot"].widget.choices = [(value, value)]


class DischargeForm(StyledFormMixin, forms.Form):
    summary = forms.CharField(
        label="Discharge summary",
        widget=forms.Textarea(attrs={"rows": 6, "placeholder": "Course in hospital, treatment given, condition at discharge, medicines and follow-up advice"}),
    )


class PaymentForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["amount", "method", "reference"]
        widgets = {
            "amount": forms.NumberInput(attrs={"min": "1", "step": "0.01", "inputmode": "decimal"}),
            "reference": forms.TextInput(attrs={"placeholder": "UPI ref, card slip or claim no."}),
        }


class VitalsForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Vitals
        fields = ["bp_systolic", "bp_diastolic", "pulse", "temperature", "spo2", "weight"]
        widgets = {f: forms.NumberInput(attrs={"inputmode": "decimal"}) for f in
                   ["bp_systolic", "bp_diastolic", "pulse", "temperature", "spo2", "weight"]}

    RANGES = {"bp_systolic": (50, 260), "bp_diastolic": (30, 160), "pulse": (20, 250),
              "temperature": (90, 110), "spo2": (50, 100), "weight": (0.5, 350)}

    def clean(self):
        data = super().clean()
        if not any(data.get(f) is not None for f in self.RANGES):
            raise forms.ValidationError("Enter at least one reading.")
        for field, (low, high) in self.RANGES.items():
            value = data.get(field)
            if value is not None and not (low <= value <= high):
                self.add_error(field, f"Check this value (expected {low}–{high}).")
        if (data.get("bp_systolic") is None) != (data.get("bp_diastolic") is None):
            self.add_error("bp_diastolic", "Enter both BP numbers.")
        return data


class MedicineForm(StyledFormMixin, forms.ModelForm):
    class Meta:
        model = Medicine
        fields = ["name", "generic_name", "form", "unit_price", "reorder_level"]


class StockReceiveForm(StyledFormMixin, forms.Form):
    medicine = forms.ModelChoiceField(queryset=Medicine.objects.all())
    batch_no = forms.CharField(max_length=40, label="Batch number")
    expiry_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    quantity = forms.IntegerField(min_value=1, max_value=100000)


class DispenseForm(StyledFormMixin, forms.Form):
    medicine = forms.ModelChoiceField(queryset=Medicine.objects.all())
    quantity = forms.IntegerField(min_value=1, max_value=1000)


class LabOrderForm(StyledFormMixin, forms.Form):
    test = forms.ModelChoiceField(queryset=LabTest.objects.all())
    priority = forms.ChoiceField(choices=LabOrder.PRIORITIES)
    clinical_notes = forms.CharField(max_length=200, required=False, label="Clinical notes")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["test"].label_from_instance = lambda t: f"{t.name} · ₹{t.price:,.0f}"


class LabResultForm(StyledFormMixin, forms.Form):
    result_value = forms.DecimalField(max_digits=10, decimal_places=2, required=False, label="Result value")
    result_text = forms.CharField(max_length=200, required=False, label="Or text result",
                                  help_text="For tests like blood culture: e.g. 'No growth after 48 hours'.")
    remarks = forms.CharField(max_length=200, required=False)

    def clean(self):
        data = super().clean()
        if data.get("result_value") is None and not data.get("result_text"):
            raise forms.ValidationError("Enter a numeric result or a text result.")
        return data
