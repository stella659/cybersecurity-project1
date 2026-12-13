import logging
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.signals import user_login_failed
from django.core.exceptions import ValidationError
from django.db.models import F
from django.dispatch import receiver
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views import generic
from .models import Choice, Question
from django.contrib.auth.decorators import login_required

logger = logging.getLogger(__name__)


class IndexView(generic.ListView):
    template_name = "polls/index.html"
    context_object_name = "latest_question_list"

    def get_queryset(self):
        query = self.request.GET.get("q", "")

        # flaw 3 A03:2021 injection: user input is concatenated into SQL
        sql = (
            "SELECT * FROM polls_question "
            "WHERE pub_date <= datetime('now') "
            "AND question_text LIKE '%%" + query + "%%' "
            "ORDER BY pub_date DESC LIMIT 5"
        )
        return Question.objects.raw(sql)

        # fix 3: comment out lines 27-33 and then uncomment lines 36-39. The ORM sends the search text separately from the sql -> it's never executed as code.
        # return Question.objects.filter(
        #     pub_date__lte=timezone.now(),
        #     question_text__icontains=query,
        # ).order_by("-pub_date")[:5]


class DetailView(generic.DetailView):
    model = Question
    template_name = "polls/detail.html"

    def get_queryset(self):
        """Excludes any questions that aren't published yet."""
        return Question.objects.filter(pub_date__lte=timezone.now())


# flaw 1 A01:2021 Broken Access Control: anyone can see the results of unpublished questions by changing the id in the URL
class ResultsView(generic.DetailView):
    model = Question
    template_name = "polls/results.html"

    # fix 1: uncomment two lines below -> results page then only finds questions whose publication date has passed, others return 404
    # def get_queryset(self):
    #     return Question.objects.filter(pub_date__lte=timezone.now())


def vote(request, question_id):
    question = get_object_or_404(
        Question,
        pk=question_id,
        pub_date__lte=timezone.now(),
    )
    try:
        selected_choice = question.choice_set.get(pk=request.POST["choice"])
    except (KeyError, Choice.DoesNotExist, ValueError):
        return render(request, "polls/detail.html", {
            "question": question,
            "error_message": "You didn't select a choice.",
        })
    else:
        selected_choice.votes = F("votes") + 1
        selected_choice.save()
        return HttpResponseRedirect(reverse("polls:results", args=(question.id,)))

@login_required
def create_question(request):
    error = ""
    if request.method == "POST":
        text = request.POST.get("question_text", "").strip()
        choices = [c.strip() for c in request.POST.getlist("choice") if c.strip()]
        if not text or len(choices) < 2:
            error = "Write a question and at least two choices."
        else:
            question = Question.objects.create(
                question_text=text[:200], pub_date=timezone.now()
            )
            for choice in choices:
                question.choice_set.create(choice_text=choice[:200])
            return redirect("polls:detail", question.id)
    return render(request, "polls/create.html", {"error": error})

def register(request):
    error = ""
    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        if not username or not password:
            error = "Username and password are required."
        elif User.objects.filter(username=username).exists():
            error = "Username is taken."
        else:
            # flaw 4 A07:2021 Identification and Authentication Failures: any password is accepted, even "1".
            # fix 4: uncomment lines 108-111 password is the checked before account is created
            #try:
            #    validate_password(password, User(username=username))
            #except ValidationError as e:
            #    return render(request, "polls/register.html", {"error": " ".join(e.messages)})

            User.objects.create_user(username=username, password=password)
            return redirect("polls:login")
    return render(request, "polls/register.html", {"error": error})


# flaw 5 A09:2021 Security Logging and Monitoring Failures: failed logins are not logged, so password guessing goes unnoticed
# fix 5:uncomment lines 120-124, every failed login is logged as a warning
#@receiver(user_login_failed)
#def log_failed_login(sender, credentials, request, **kwargs):
#    ip = request.META.get("REMOTE_ADDR") if request else "unknown"
#    logger.warning("%s Failed login: username=%r ip=%s",
#                    timezone.localtime(), credentials.get("username"), ip)
        