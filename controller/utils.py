from django.core.exceptions import ValidationError
from .models import ParticipationRule, ProgramParticipant, Student

def check_registration_limits(target, program):
    """
    Validates if a student or house can register for a program based on ParticipationRule buckets.
    target: can be a Student instance or a house name (string)
    program: Program instance
    """
    if not target or not program:
        return

    is_student = isinstance(target, Student)
    fest = getattr(program, 'fest', None)

    # 1. Fetch all ParticipationRule objects linked to the program
    rules = program.applied_rules.all()
    if fest:
        rules = rules.filter(fest=fest)

    for rule in rules:
        if rule.scope == 'Student' and is_student:
            student = target
            # Count how many programs from this rule's bucket the student is already registered for
            bucket_program_ids = rule.programs.values_list('id', flat=True)
            current_count = ProgramParticipant.objects.filter(
                participant=student,
                program_id__in=bucket_program_ids
            ).exclude(program=program).count()

            if current_count >= rule.max_allowed:
                raise ValidationError(
                    f"Student '{student.name}' cannot join '{program.name}'. Limit reached: {current_count}/{rule.max_allowed} for rule '{rule.name}'."
                )

        elif rule.scope == 'House':
            house_name = target if not is_student else getattr(target, 'house', None)
            if house_name:
                bucket_program_ids = rule.programs.values_list('id', flat=True)
                current_count = ProgramParticipant.objects.filter(
                    participant__house__iexact=house_name,
                    program_id__in=bucket_program_ids
                ).exclude(program=program).values('program_id').distinct().count()

                if current_count >= rule.max_allowed:
                    raise ValidationError(
                        f"House '{house_name}' cannot register for '{program.name}'. Limit reached: {current_count}/{rule.max_allowed} for rule '{rule.name}'."
                    )

# Alias for backward compatibility
def check_student_program_limits(student, program, fest=None):
    return check_registration_limits(student, program)

from .services import validate_assignment, run_auto_assigner

