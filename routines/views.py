from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate, login, logout
from .models import Routine, Department, Faculty, FacultyAdminProfile, DeptAdminProfile, Teacher, Room, Timeslot, Course
import csv
from django.http import HttpResponse


# PUBLIC & AUTHENTICATION VIEWS
def landing_page(request):
    return render(request, 'routines/index.html')

def redirect_based_on_role(user):
    if user.is_superuser:
        return redirect('superuser_dashboard')
    elif hasattr(user, 'facultyadminprofile'):
        return redirect('faculty_admin_dashboard')
    elif hasattr(user, 'deptadminprofile'):
        return redirect('dept_admin_dashboard')
    elif hasattr(user, 'teacher'):
        return redirect('teacher_dashboard')
    return redirect('landing_page')

def user_login(request):
    if request.user.is_authenticated:
        return redirect_based_on_role(request.user)
        
    if request.method == 'POST':
        u = request.POST.get('username', '').strip()
        p = request.POST.get('password', '').strip()
        user = authenticate(request, username=u, password=p)
        if user is not None:
            login(request, user)
            return redirect_based_on_role(user)
        else:
            messages.error(request, "Invalid credentials. Unauthorized clearance denied.")
    return render(request, 'routines/login.html')

def user_logout(request):
    logout(request)
    return redirect('landing_page')


# SUPERUSER MASTER DASHBOARD (Not Completed Yet)
@login_required(login_url='login')
def superuser_dashboard(request):
    if not request.user.is_superuser:
        return redirect('login')
        
    faculties = Faculty.objects.all()
    selected_faculty_id = request.GET.get('faculty', 'All')
    selected_dept_id = request.GET.get('department', 'All')
    selected_day = request.GET.get('day', 'All')
    
    departments = Department.objects.all()
    routines = Routine.objects.all()
    
    if selected_faculty_id != 'All':
        departments = departments.filter(faculty_id=selected_faculty_id)
        routines = routines.filter(department__faculty_id=selected_faculty_id)
        
    if selected_dept_id != 'All':
        routines = routines.filter(department_id=selected_dept_id)
        
    if selected_day != 'All':
        routines = routines.filter(day_of_week=selected_day)
        
    routines = routines.select_related('course', 'teacher', 'room', 'department', 'timeslot')
    
    stats = {
        'total_faculties': faculties.count(),
        'total_depts': Department.objects.count(),
        'active_classes': Routine.objects.count(),
    }
    
    days = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
    
    context = {
        'faculties': faculties,
        'departments': departments,
        'routines': routines,
        'selected_faculty': selected_faculty_id,
        'selected_dept': selected_dept_id,
        'selected_day': selected_day,
        'stats': stats,
        'days': days,
    }
    return render(request, 'routines/superuser.html', context)


def view_routine(request):
    return HttpResponse("Public routine view (Branch 9) | <a href='/'>Home</a>")



# FACULTY ADMIN WORKSPACE
@login_required(login_url='login')
def faculty_admin_dashboard(request):
    # 1. Get Logged-in Faculty Admin Profile and their assigned Faculty
    faculty_profile = get_object_or_404(FacultyAdminProfile, user=request.user)
    current_faculty = faculty_profile.faculty 

    # 2. Handle Form Submissions (POST Requests) with Faculty Lockdown Security
    if request.method == 'POST':
        action = request.POST.get('action')

        # Action A: Create Room (Faculty Locked)
        if action == 'create_room':
            room_number = request.POST.get('room_number')
            floor_no = request.POST.get('floor_no')
            capacity = request.POST.get('capacity')
            class_type = request.POST.get('class_type')
            is_online = request.POST.get('is_online') == 'on'
            
            # SECURITY & LOGIC CHECK: Prevent duplicate room on the same floor
            if Room.objects.filter(room_number=room_number, floor_no=floor_no, faculty=current_faculty).exists():
                messages.error(request, f"Error: Room {room_number} already exists on {floor_no}!")
            else:
                Room.objects.create(
                    room_number=room_number, 
                    floor_no=floor_no,
                    capacity=capacity, 
                    class_type=class_type,
                    is_online=is_online,
                    faculty=current_faculty
                )
                messages.success(request, f"Success: Room {room_number} created successfully on {floor_no}!")
                
            return redirect('faculty_admin_dashboard')

        # Action B: Create Department (Automatically bind to this admin's faculty!)
        elif action == 'create_department':
            name = request.POST.get('name')
            if Department.objects.filter(name__iexact=name, faculty=current_faculty).exists():
                messages.error(request, f"Error: Department '{name}' already exists!")
            else:
                Department.objects.create(
                    name=name, 
                    faculty=current_faculty
                )
                messages.success(request, f"Success: Department {name} created successfully!")
                
            return redirect('faculty_admin_dashboard')

        # Action C: Create Dept Admin Profile
        elif action == 'create_dept_admin':
            username = request.POST.get('username')
            password = request.POST.get('password')
            dept_id = request.POST.get('department')
            
            # Security Check 1: Prevent IntegrityError for duplicate username
            if User.objects.filter(username=username).exists():
                messages.error(request, f"Error: Username '{username}' is already taken! Please try a different one.")
            else:
                # Security Check 2: Ensure target dept belongs to this admin's faculty
                dept = get_object_or_404(Department, id=dept_id, faculty=current_faculty)
                
                # Create the user and profile
                user = User.objects.create_user(username=username, password=password)
                from .models import DeptAdminProfile
                DeptAdminProfile.objects.create(user=user, department=dept)
                
                messages.success(request, f"Success: Department Admin '{username}' created successfully!")
                
            return redirect('faculty_admin_dashboard')

        # Action D: Create Course
        elif action == 'create_course':
            course_code = request.POST.get('course_code')
            title = request.POST.get('title')
            dept_id = request.POST.get('department')
            
            # Security Check 1: Ensure target dept belongs to this admin's faculty
            dept = get_object_or_404(Department, id=dept_id, faculty=current_faculty)
            
            # Security Check 2: Prevent IntegrityError for duplicate course code
            if Course.objects.filter(course_code=course_code).exists():
                messages.error(request, f"Error: Course code '{course_code}' already exists! Please use a different code.")
            else:
                Course.objects.create(course_code=course_code, title=title, department=dept)
                messages.success(request, f"Success: Course '{course_code} - {title}' created successfully!")
                
            return redirect('faculty_admin_dashboard')

        # Action E: Super Admin Class Assignment 
        elif action == 'assign_class':
            dept_id = request.POST.get('department')
            dept = get_object_or_404(Department, id=dept_id, faculty=current_faculty)
            
            teacher = get_object_or_404(Teacher, id=request.POST.get('teacher'), department__faculty=current_faculty)
            course = get_object_or_404(Course, id=request.POST.get('course'), department__faculty=current_faculty)
            timeslot = get_object_or_404(Timeslot, id=request.POST.get('timeslot'))
            
            class_type = request.POST.get('class_type', 'Theory')
            is_online_raw = request.POST.get('is_online', 'false')
            is_online = True if is_online_raw == 'true' else False
            
            section = request.POST.get('section', '').strip()
            if class_type != 'Lab' or not section:
                section = None
            room = None
            if not is_online:
                room_id = request.POST.get('room')
                if room_id:
                    room = get_object_or_404(Room, id=room_id)
                else:
                    messages.error(request, "Validation Error: On-Campus (Offline) classes must have an assigned classroom.")
                    return redirect('faculty_admin_dashboard')

            routine_id = request.POST.get('routine_id')
            is_update_operation = False
            
            from django.core.exceptions import ValidationError
            from django.db import IntegrityError
            
            try:
                if routine_id:
                    routine_instance = get_object_or_404(Routine, id=routine_id, department__faculty=current_faculty)
                    is_update_operation = True
                else: 
                    routine_instance = Routine()

                routine_instance.department = dept
                routine_instance.teacher = teacher
                routine_instance.course = course
                routine_instance.room = room
                routine_instance.timeslot = timeslot
                routine_instance.day_of_week = request.POST.get('day_of_week')
                routine_instance.semester = request.POST.get('semester')
                routine_instance.group_no = request.POST.get('group_no')
                routine_instance.class_type = class_type
                routine_instance.is_online = is_online
                routine_instance.section = section
                 
                routine_instance.full_clean() 
                routine_instance.save() 
                
                if is_update_operation:
                    messages.success(request, f"Success: Routine instance updated successfully for {course.course_code}!")
                else:
                    messages.success(request, f"Success: Routine assigned successfully for {course.course_code}!")
                
            except ValidationError as e:
                for err in e.messages:
                    messages.error(request, f"Validation Error: {err}")
                    
            except IntegrityError:
                messages.error(request, "Database Error: A scheduling conflict occurred. Please check the room or timeslot integration.")

            return redirect('faculty_admin_dashboard')

    # 3. GET Method: DATA ISOLATION LAYER (Locking Querysets to current faculty)
    # Only pull departments belonging to this specific Faculty Admin
    departments = Department.objects.filter(faculty=current_faculty).order_by('name')
    
    # Filter courses and teachers that only belong to this Faculty's departments
    courses = Course.objects.filter(department__in=departments).order_by('course_code')
    teachers = Teacher.objects.filter(department__in=departments).order_by('name')
    
    # Rooms and Timeslots can remain globally accessible for scheduling availability
    rooms = Room.objects.filter(faculty=current_faculty).order_by('room_number')
    timeslots = Timeslot.objects.all().order_by('start_time')
    days = ['Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

    # 4. Advanced Isolated Search Hub
    master_routines = None
    if 'search_dept' in request.GET:
        master_routines = Routine.objects.filter(department__in=departments).select_related(
            'course', 'teacher', 'room', 'timeslot', 'department'
        )
    search_dept = request.GET.get('search_dept')
    search_day = request.GET.get('search_day')
    search_room = request.GET.get('search_room')
    search_time = request.GET.get('search_time')
    search_teacher = request.GET.get('search_teacher')

    # BASE FILTER CRITICAL SAFEGUARD: By default, fetch ALL routines within this faculty's departments
    
    if search_dept:
        master_routines = master_routines.filter(department_id=search_dept)
    if search_day:
        master_routines = master_routines.filter(day_of_week=search_day)
    if search_room:
        master_routines = master_routines.filter(room_id=search_room)
    if search_time:
        master_routines = master_routines.filter(timeslot_id=search_time)
    if search_teacher:
        master_routines = master_routines.filter(teacher_id=search_teacher)

    # 5. CSV Export Engine (Isolated Data Output Only)
    if request.GET.get('export_csv') == '1' and master_routines is not None:
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{current_faculty.name}_Routine_Grid.csv"'
        writer = csv.writer(response)
        writer.writerow(['Department', 'Day', 'Time', 'Course Code', 'Course Title', 'Teacher', 'Room', 'Semester', 'Group'])
        
        for r in master_routines:
            writer.writerow([r.department.name, r.day_of_week, f"{r.timeslot.start_time}", r.course.course_code, r.course.title, r.teacher.name, r.room.room_number, r.semester, r.group_no])
        return response
    

    context = {
        'faculty_profile': faculty_profile,
        'current_faculty': current_faculty,
        'departments': departments,
        'rooms': rooms,
        'teachers': teachers,
        'courses': courses,
        'timeslots': timeslots,
        'days': days,
        'master_routines': master_routines,
    }
    return render(request, 'routines/faculty_admin.html', context)

# ======================
# TEMPORARY PLACEHOLDERS
# ======================

@login_required(login_url='login')
def dept_admin_dashboard(request):
    if not hasattr(request.user, 'deptadminprofile'):
        return redirect('login')
    return HttpResponse("Dept Admin dashboard (Branch 7) | <a href='/logout/'>Logout</a>")

@login_required(login_url='login')
def teacher_dashboard(request):
    if not hasattr(request.user, 'teacher'):
        return redirect('login')
    return HttpResponse("Teacher dashboard (Branch 8) | <a href='/logout/'>Logout</a>")


@login_required(login_url='login')
def delete_routine(request, routine_id):
    routine = get_object_or_404(Routine, id=routine_id)
    routine.delete()
    messages.success(request, "Routine block wiped successfully.")
    return redirect_based_on_role(request.user)