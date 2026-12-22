# CashPulse 🇪🇬

### A Community-Driven ATM Locator Platform for Egypt

**Find ATMs. Check services. Share real-world updates.**

CashPulse is a Python and Django-based platform designed to make finding and using ATMs in Egypt easier and more reliable.

It helps users discover ATM locations, explore available banking services, report changes, and contribute to keeping ATM information accurate through community participation.

The core idea is simple: **people who use ATMs can help others make better decisions before visiting them.**

---

🌐 **Live Demo:** [Open CashPulse](https://cashpulse-production-ae8fb3fd.up.railway.app/)

---

## 🚀 Project Overview

Finding an ATM is only part of the problem.

Users also need to know:

- Is the ATM still at its listed location?
- Is it currently reported as operational?
- Does it support cash withdrawal or deposits?
- Does it provide the service they need?
- Is the available information recent and reliable?

Traditional ATM directories may not always reflect real-world changes.

CashPulse addresses this challenge through an interactive map, structured ATM information, REST APIs, and a community-driven reporting and verification workflow.

**Project Status:** Beta testing and active development.

The current beta testing period is planned for one month. During this period, the focus is on collecting real user feedback, identifying issues, improving existing features, and refining the overall experience.

---

## 🎯 The Problem

ATM information can become outdated.

A machine may be removed, relocated, temporarily unavailable, or no longer provide a particular service, while its information remains unchanged in traditional directories.

This can lead to unnecessary trips, wasted time, and frustrating experiences.

CashPulse aims to reduce this gap between listed information and real-world ATM conditions.

## 💡 The Solution

CashPulse combines location-based discovery with community contributions.

Users can explore ATM locations and services, while also helping maintain the information by submitting reports, verifying changes, and adding missing ATMs.

Rather than relying exclusively on static datasets, the platform is designed to become increasingly useful through ongoing community participation.

---

## ✨ Key Features

### 🗺️ Interactive ATM Map

- Explore ATM locations across Egypt.
- View ATM locations and associated bank information.
- Use device geolocation to find nearby ATMs.
- Navigate the map by governorate.
- Open ATM details directly from map markers.
- Get directions to an ATM.

### 🔎 Search and Filtering

Find ATMs using relevant information, including:

- Bank.
- Verification status.
- Operational status.
- Available banking services.

Supported service categories include:

- Cash withdrawal.
- Cash deposit.
- Currency exchange.

### 👥 Community Contributions

Users can help improve ATM information by:

- Submitting new ATM locations.
- Providing information about available services.
- Reporting changes and service issues.
- Sharing observations based on real-world visits.

### ✅ Community-Based Verification

Data reliability is a core part of CashPulse.

The platform includes a structured verification workflow designed to reduce inaccurate or unconfirmed changes.

Key rules include:

- Independent community contributions.
- Two distinct users required for community-based confirmation.
- ATM creators cannot verify their own submissions.
- Duplicate verifications are prevented.
- Reports without an identifiable reporting user are excluded from community confirmation.
- Database constraints provide additional data-integrity protection.
- Administrators can perform direct verification.

### 📍 Visit-Based Feedback

CashPulse connects real-world ATM visits with user feedback.

The workflow includes:

- Recording ATM visits.
- Retrieving visits awaiting feedback.
- Submitting feedback after a visit.
- Reporting whether the ATM was actually found.
- Sharing updated information about ATM status and available services.

This helps connect information displayed on the map with actual user experiences.

### 🔌 REST API

The project provides REST API functionality for core ATM operations, including:

- ATM data retrieval.
- Banking information.
- Community reports.
- Verification workflows.
- ATM visits.
- Customer feedback.

The API is built using Django REST Framework.

### 🛠️ Administrative Data Import

CashPulse includes an administrative workflow for preparing initial ATM datasets.

It supports:

- Uploading GeoJSON and JSON files.
- Processing imported records.
- Reviewing candidate ATM locations.
- Selecting records for approval.
- Creating new ATM records or reusing existing records.

This functionality is intended primarily for initial data preparation. Long-term data maintenance is designed to rely mainly on community participation.

---

## 🧠 Data Reliability Approach

One of the main design considerations in CashPulse is preventing a single unverified report from automatically changing important ATM information.

The community reporting workflow uses independent user contributions and confirmation rules before applying eligible changes.

The system also maintains a structured approach to recording ATM changes, helping make data updates more traceable.

The goal is not simply to display ATM locations, but to build a platform where the information becomes more useful and trustworthy over time.

---

## 🛠️ Technology Stack

| Component             | Technology                 |
| --------------------- | -------------------------- |
| Programming Language  | Python                     |
| Backend Framework     | Django                     |
| REST API              | Django REST Framework      |
| Database              | SQLite (development setup) |
| Frontend              | HTML, CSS, JavaScript      |
| Interactive Maps      | Leaflet.js                 |
| Map Data              | OpenStreetMap              |
| Filtering             | django-filter              |
| Development Utilities | django-extensions          |
| Version Control       | Git and GitHub             |

---

## 🏗️ Project Structure

```text
CashPulse/
│
├── accounts/
│   ├── migrations/
│   ├── templates/
│   ├── models.py
│   ├── forms.py
│   ├── views.py
│   └── urls.py
│
├── atms/
│   ├── management/
│   ├── migrations/
│   ├── services/
│   │   └── report_approval.py
│   ├── templates/
│   ├── models.py
│   ├── serializers.py
│   ├── permissions.py
│   ├── views.py
│   ├── tests.py
│   └── urls.py
│
├── config/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── manage.py
├── requirements.txt
└── .gitignore
```

---

## ⚙️ Getting Started

### Prerequisites

- Python 3.x
- Git
- pip

### 1. Clone the Repository

```bash
git clone https://github.com/mahmoud01014826580/CashPulse.git
cd CashPulse
```

### 2. Create a Virtual Environment

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Configure the required Django environment variables before starting the application.

At minimum, provide a secure `DJANGO_SECRET_KEY` value.

### 5. Apply Database Migrations

```bash
python manage.py migrate
```

### 6. Create an Administrator Account

```bash
python manage.py createsuperuser
```

### 7. Run the Development Server

```bash
python manage.py runserver
```

Open the application at:

```text
http://127.0.0.1:8000/
```

---

## 🧪 Testing

CashPulse includes automated tests covering important application workflows, including:

- ATM verification rules.
- ATM detail permissions.
- Community report approval.
- Data consistency and confirmation behavior.

Run the ATM application tests using:

```bash
python manage.py test atms.tests
```

The current test suite includes **20 automated tests**, which have passed successfully in the development environment.

---

## 🗺️ Future Development

CashPulse is an evolving project. Planned improvements include:

- Expanding ATM coverage across Egyptian governorates.
- Improving the accuracy and freshness of ATM information.
- Enhancing the community reporting and verification experience.
- Improving the mobile user experience.
- Refining operational-status reporting.
- Collecting real-world user feedback and addressing reported issues.
- Exploring opportunities for collaboration with banks and relevant organizations.

---

## 🤝 Beta Testing & Community Feedback

The current beta version is intended for a one-month testing period.

During this period, real user feedback will help guide development priorities.

I welcome:

- Feature suggestions.
- Bug reports.
- Usability feedback.
- Ideas for improving ATM data accuracy.
- Suggestions for future development.

**Every observation can help make CashPulse better.**

---

## 👨‍💻 About the Project

CashPulse is an independently developed project built with Python and Django.

It started from a practical problem: ATM information is not always accurate or up to date, and users often discover this only after reaching the location.

The project is an opportunity to apply backend development concepts to a real-world problem while exploring data integrity, REST API design, community-driven systems, and location-based services.

**The vision is to make ATM access easier through better information and community collaboration.**

---

### Built with ❤️ in Egypt 🇪🇬

**CashPulse — Find ATMs. Share updates. Make cash access easier.**
