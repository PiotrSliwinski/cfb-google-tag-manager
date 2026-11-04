"""
Event Definitions for CFB Google Tag Manager

Central registry of all dataLayer events fired by:
  - cfb-website-v3  (Next.js website)
  - cfb-booking-08  (Booking widget embedded in website)

Each event definition specifies:
  - The dataLayer event name (what the code pushes)
  - The dataLayer variables it carries
  - Whether it should trigger a GA4 event tag
  - Whether it should trigger a Google Ads conversion tag
  - Whether it should trigger a Meta Pixel event
"""

from dataclasses import dataclass, field


@dataclass
class EventVariable:
    """A dataLayer variable used by an event."""

    name: str  # variable name in GTM (e.g. "DLV - transaction_id")
    dl_key: str  # dataLayer key path (e.g. "transaction_id")


@dataclass
class EventDef:
    """Definition of a single dataLayer event and how GTM should handle it."""

    # DataLayer event name (the 'event' key value)
    event_name: str

    # Human-readable description
    description: str

    # Source: 'website', 'booking_widget', or 'both'
    source: str

    # GA4 event name to fire (None = don't create GA4 tag for this event)
    ga4_event_name: str | None = None

    # GA4 event parameters to forward (list of EventVariable)
    ga4_params: list[EventVariable] = field(default_factory=list)

    # Whether this is a Google Ads conversion event
    ads_conversion: bool = False

    # Conversion label key in config (e.g. "google_ads_conversion_label_booking")
    ads_conversion_label_key: str | None = None

    # Meta Pixel event type (None = don't fire Meta Pixel)
    meta_event: str | None = None

    # Priority: 'high' for conversion events, 'medium' for engagement, 'low' for debug
    priority: str = "medium"

    # Trigger type: 'custom_event' (default) or 'link_click'
    trigger_type: str = "custom_event"

    # For link_click triggers: the URL pattern to match (e.g. "tel:" or "google.com/maps")
    link_click_url_contains: str | None = None

    # Fixed conversion value (for Ads conversion tags that don't use dataLayer value)
    ads_conversion_value: float | None = None

    # Currency for fixed conversion value
    ads_conversion_currency: str | None = None


# ---------------------------------------------------------------------------
# DataLayer Variables (union of all variables used across events)
# ---------------------------------------------------------------------------

DATALAYER_VARIABLES = [
    # Booking flow
    EventVariable("DLV - event_category", "event_category"),
    EventVariable("DLV - event_label", "event_label"),
    EventVariable("DLV - transaction_id", "transaction_id"),
    EventVariable("DLV - currency", "currency"),
    EventVariable("DLV - value", "value"),
    EventVariable("DLV - items", "items"),
    # Service / Doctor
    EventVariable("DLV - item_id", "item_id"),
    EventVariable("DLV - item_name", "item_name"),
    EventVariable("DLV - item_category", "item_category"),
    EventVariable("DLV - item_list_name", "item_list_name"),
    EventVariable("DLV - specialty_id", "specialty_id"),
    EventVariable("DLV - specialty_name", "specialty_name"),
    EventVariable("DLV - doctor_id", "doctor_id"),
    EventVariable("DLV - doctor_name", "doctor_name"),
    EventVariable("DLV - doctor_count", "doctor_count"),
    # Appointment
    EventVariable("DLV - appointment_date", "appointment_date"),
    EventVariable("DLV - appointment_time", "appointment_time"),
    EventVariable("DLV - available_slots", "available_slots"),
    # Booking step
    EventVariable("DLV - step_number", "step_number"),
    EventVariable("DLV - step_name", "step_name"),
    EventVariable("DLV - step_type", "step_type"),
    EventVariable("DLV - total_steps", "total_steps"),
    EventVariable("DLV - from_step", "from_step"),
    EventVariable("DLV - to_step", "to_step"),
    EventVariable("DLV - time_spent_seconds", "time_spent_seconds"),
    # Form
    EventVariable("DLV - form_name", "form_name"),
    EventVariable("DLV - field_name", "field_name"),
    EventVariable("DLV - field_type", "field_type"),
    EventVariable("DLV - error_message", "error_message"),
    # Search
    EventVariable("DLV - search_term", "search_term"),
    EventVariable("DLV - search_type", "search_type"),
    EventVariable("DLV - results_count", "results_count"),
    # Button
    EventVariable("DLV - button_name", "button_name"),
    EventVariable("DLV - button_location", "button_location"),
    EventVariable("DLV - button_type", "button_type"),
    # Error / Performance
    EventVariable("DLV - description", "description"),
    EventVariable("DLV - fatal", "fatal"),
    EventVariable("DLV - error_type", "error_type"),
    EventVariable("DLV - error_location", "error_location"),
    EventVariable("DLV - endpoint", "endpoint"),
    EventVariable("DLV - method", "method"),
    EventVariable("DLV - status_code", "status_code"),
    EventVariable("DLV - data_type", "data_type"),
    EventVariable("DLV - duration_ms", "duration_ms"),
    # Meta Pixel
    EventVariable("DLV - conversion_type", "conversion_type"),
    EventVariable("DLV - event_id", "event_id"),
    EventVariable("DLV - content_name", "content_name"),
    # Booking type / clinic
    EventVariable("DLV - booking_type", "booking_type"),
    EventVariable("DLV - clinic_name", "clinic_name"),
]

# ---------------------------------------------------------------------------
# Event Definitions
# ---------------------------------------------------------------------------

EVENT_DEFINITIONS: list[EventDef] = [
    # ======================================================================
    # HIGH PRIORITY: Conversion events (Google Ads + Meta Pixel)
    # ======================================================================
    EventDef(
        event_name="purchase",
        description="Booking completed successfully (e-commerce purchase pattern)",
        source="booking_widget",
        ga4_event_name="purchase",
        ga4_params=[
            EventVariable("DLV - transaction_id", "transaction_id"),
            EventVariable("DLV - value", "value"),
            EventVariable("DLV - currency", "currency"),
            EventVariable("DLV - items", "items"),
            EventVariable("DLV - appointment_date", "appointment_date"),
            EventVariable("DLV - appointment_time", "appointment_time"),
        ],
        ads_conversion=True,
        ads_conversion_label_key="google_ads_conversion_label_booking",
        meta_event=None,  # Meta handled via separate 'conversion' event
        priority="high",
    ),
    EventDef(
        event_name="conversion",
        description="Generic conversion event (used by Meta Pixel Lead + booking confirmation)",
        source="booking_widget",
        ga4_event_name=None,  # Already tracked via 'purchase'
        meta_event="Lead",
        ads_conversion=True,
        ads_conversion_label_key="google_ads_conversion_label_lead",
        priority="high",
    ),
    EventDef(
        event_name="phone_call_click",
        description="User clicks a tel: link to call the clinic",
        source="website",
        ga4_event_name="phone_call_click",
        ga4_params=[],
        ads_conversion=True,
        ads_conversion_label_key="google_ads_conversion_label_phone_call",
        ads_conversion_value=15.0,
        ads_conversion_currency="EUR",
        priority="high",
        trigger_type="link_click",
        link_click_url_contains="tel:",
    ),
    EventDef(
        event_name="directions_click",
        description="User clicks the Google Maps directions link",
        source="website",
        ga4_event_name="directions_click",
        ga4_params=[],
        ads_conversion=True,
        ads_conversion_label_key="google_ads_conversion_label_directions",
        ads_conversion_value=10.0,
        ads_conversion_currency="EUR",
        priority="high",
        trigger_type="link_click",
        link_click_url_contains="google.com/maps",
    ),

    # ======================================================================
    # MEDIUM PRIORITY: Booking funnel events (GA4 tracking)
    # ======================================================================
    EventDef(
        event_name="begin_checkout",
        description="User starts the booking process",
        source="booking_widget",
        ga4_event_name="begin_checkout",
        ga4_params=[
            EventVariable("DLV - booking_type", "booking_type"),
            EventVariable("DLV - clinic_name", "clinic_name"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="view_item_list",
        description="User views list of services or doctors",
        source="booking_widget",
        ga4_event_name="view_item_list",
        ga4_params=[
            EventVariable("DLV - item_list_name", "item_list_name"),
            EventVariable("DLV - items", "items"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="select_item",
        description="User selects a service or doctor",
        source="booking_widget",
        ga4_event_name="select_item",
        ga4_params=[
            EventVariable("DLV - items", "items"),
            EventVariable("DLV - item_list_name", "item_list_name"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="view_availability",
        description="User views available appointment time slots",
        source="booking_widget",
        ga4_event_name="view_availability",
        ga4_params=[
            EventVariable("DLV - doctor_id", "doctor_id"),
            EventVariable("DLV - doctor_name", "doctor_name"),
            EventVariable("DLV - available_slots", "available_slots"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="add_to_cart",
        description="User selects a time slot for appointment",
        source="booking_widget",
        ga4_event_name="add_to_cart",
        ga4_params=[
            EventVariable("DLV - items", "items"),
            EventVariable("DLV - currency", "currency"),
            EventVariable("DLV - value", "value"),
            EventVariable("DLV - appointment_date", "appointment_date"),
            EventVariable("DLV - appointment_time", "appointment_time"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="view_booking_summary",
        description="User views booking confirmation/summary before final submit",
        source="booking_widget",
        ga4_event_name="view_booking_summary",
        ga4_params=[
            EventVariable("DLV - doctor_name", "doctor_name"),
            EventVariable("DLV - appointment_date", "appointment_date"),
            EventVariable("DLV - appointment_time", "appointment_time"),
        ],
        priority="medium",
    ),

    # ======================================================================
    # Booking step tracking
    # ======================================================================
    EventDef(
        event_name="booking_step",
        description="User progresses through a booking step (view/complete/skip/back)",
        source="booking_widget",
        ga4_event_name="booking_step",
        ga4_params=[
            EventVariable("DLV - step_number", "step_number"),
            EventVariable("DLV - step_name", "step_name"),
            EventVariable("DLV - step_type", "step_type"),
            EventVariable("DLV - total_steps", "total_steps"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="booking_step_back",
        description="User navigates backwards in booking flow",
        source="booking_widget",
        ga4_event_name="booking_step_back",
        ga4_params=[
            EventVariable("DLV - from_step", "from_step"),
            EventVariable("DLV - to_step", "to_step"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="booking_abandoned",
        description="User abandons booking flow mid-process",
        source="booking_widget",
        ga4_event_name="booking_abandoned",
        ga4_params=[
            EventVariable("DLV - step_number", "step_number"),
            EventVariable("DLV - step_name", "step_name"),
            EventVariable("DLV - time_spent_seconds", "time_spent_seconds"),
        ],
        priority="medium",
    ),

    # ======================================================================
    # User engagement events
    # ======================================================================
    EventDef(
        event_name="search",
        description="User performs a search (service, doctor, specialty)",
        source="booking_widget",
        ga4_event_name="search",
        ga4_params=[
            EventVariable("DLV - search_term", "search_term"),
            EventVariable("DLV - search_type", "search_type"),
            EventVariable("DLV - results_count", "results_count"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="form_start",
        description="User starts filling out the patient form",
        source="booking_widget",
        ga4_event_name="form_start",
        ga4_params=[
            EventVariable("DLV - form_name", "form_name"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="form_field_interaction",
        description="User fills a form field",
        source="booking_widget",
        ga4_event_name="form_field_interaction",
        ga4_params=[
            EventVariable("DLV - form_name", "form_name"),
            EventVariable("DLV - field_name", "field_name"),
            EventVariable("DLV - field_type", "field_type"),
        ],
        priority="low",
    ),
    EventDef(
        event_name="form_error",
        description="Form validation error occurred",
        source="booking_widget",
        ga4_event_name="form_error",
        ga4_params=[
            EventVariable("DLV - form_name", "form_name"),
            EventVariable("DLV - field_name", "field_name"),
            EventVariable("DLV - error_message", "error_message"),
        ],
        priority="medium",
    ),
    EventDef(
        event_name="button_click",
        description="User clicks a tracked button",
        source="both",
        ga4_event_name="button_click",
        ga4_params=[
            EventVariable("DLV - button_name", "button_name"),
            EventVariable("DLV - button_location", "button_location"),
            EventVariable("DLV - button_type", "button_type"),
        ],
        priority="low",
    ),

    # ======================================================================
    # Error & performance events
    # ======================================================================
    EventDef(
        event_name="exception",
        description="Application error or exception",
        source="booking_widget",
        ga4_event_name="exception",
        ga4_params=[
            EventVariable("DLV - description", "description"),
            EventVariable("DLV - fatal", "fatal"),
            EventVariable("DLV - error_type", "error_type"),
        ],
        priority="low",
    ),
    EventDef(
        event_name="api_error",
        description="API request failed",
        source="booking_widget",
        ga4_event_name="api_error",
        ga4_params=[
            EventVariable("DLV - endpoint", "endpoint"),
            EventVariable("DLV - status_code", "status_code"),
            EventVariable("DLV - error_message", "error_message"),
        ],
        priority="low",
    ),
    EventDef(
        event_name="data_load_error",
        description="Data failed to load (specialties, doctors, slots)",
        source="booking_widget",
        ga4_event_name="data_load_error",
        ga4_params=[
            EventVariable("DLV - data_type", "data_type"),
            EventVariable("DLV - error_message", "error_message"),
        ],
        priority="low",
    ),
    EventDef(
        event_name="timing_complete",
        description="Performance timing measurement",
        source="booking_widget",
        ga4_event_name="timing_complete",
        ga4_params=[
            EventVariable("DLV - event_category", "event_category"),
            EventVariable("DLV - value", "value"),
        ],
        priority="low",
    ),
    EventDef(
        event_name="api_timing",
        description="API response time measurement",
        source="booking_widget",
        ga4_event_name="api_timing",
        ga4_params=[
            EventVariable("DLV - endpoint", "endpoint"),
            EventVariable("DLV - duration_ms", "duration_ms"),
            EventVariable("DLV - status_code", "status_code"),
        ],
        priority="low",
    ),
]


def get_events_by_priority(priority: str) -> list[EventDef]:
    return [e for e in EVENT_DEFINITIONS if e.priority == priority]


def get_conversion_events() -> list[EventDef]:
    return [e for e in EVENT_DEFINITIONS if e.ads_conversion]


def get_ga4_events() -> list[EventDef]:
    return [e for e in EVENT_DEFINITIONS if e.ga4_event_name]


def get_meta_events() -> list[EventDef]:
    return [e for e in EVENT_DEFINITIONS if e.meta_event]


def get_all_required_variables() -> list[EventVariable]:
    """Return deduplicated list of all variables needed across all events."""
    seen = set()
    result = []
    for var in DATALAYER_VARIABLES:
        if var.name not in seen:
            seen.add(var.name)
            result.append(var)
    return result
