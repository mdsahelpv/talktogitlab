# User Onboarding and Tutorial System

Comprehensive guide to the interactive onboarding experience and tutorial system for TalkToGitLab users.

## Table of Contents

- [Overview](#overview)
- [Onboarding Flow](#onboarding-flow)
- [Tutorial System](#tutorial-system)
- [API Endpoints](#api-endpoints)
- [Frontend Integration](#frontend-integration)
- [Analytics and Tracking](#analytics-and-tracking)
- [Customization](#customization)
- [Best Practices](#best-practices)

## Overview

The onboarding and tutorial system provides a structured learning experience for new users of TalkToGitLab, helping them understand and effectively use the AI-powered code intelligence platform.

### Key Features

- **Progressive Onboarding**: 6-step guided introduction to core features
- **Interactive Tutorials**: Step-by-step learning experiences for specific features
- **Progress Tracking**: Comprehensive tracking of user learning progress
- **Personalized Recommendations**: Tutorials suggested based on user experience level
- **Analytics**: Detailed metrics on user engagement and learning effectiveness
- **Flexible Architecture**: Easily extensible for new tutorials and onboarding steps

### Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Frontend UI   │    │   API Layer     │    │   Database      │
│   (React/Vue)   │◄──►│   (FastAPI)     │◄──►│   (PostgreSQL)  │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│ Onboarding Tour │    │ Progress Logic  │    │ Analytics       │
│                 │◄──►│                 │◄──►│                 │
│                 │    │                 │    │                 │
└─────────────────┘    └─────────────────┘    └─────────────────┘
```

## Onboarding Flow

### Onboarding Steps

The onboarding flow consists of 6 progressive steps designed to introduce users to TalkToGitLab's core capabilities:

#### 1. Welcome (2 minutes)
- **Title**: "Welcome to TalkToGitLab"
- **Content**: Platform introduction and feature overview
- **Goal**: Create excitement and set expectations
- **UI Elements**: Welcome modal with feature highlights

#### 2. Connect Repository (5 minutes)
- **Title**: "Connect Your First Repository"
- **Content**: GitHub/GitLab integration setup
- **Goal**: Enable users to index their code
- **UI Elements**: Repository connection wizard

#### 3. First Query (3 minutes)
- **Title**: "Ask Your First Question"
- **Content**: Introduction to AI-powered code queries
- **Goal**: Demonstrate core functionality
- **UI Elements**: Guided query interface with suggestions

#### 4. Explore Code Insights (5 minutes)
- **Title**: "Explore Code Insights"
- **Content**: Architecture analysis and dependency mapping
- **Goal**: Show advanced analysis capabilities
- **UI Elements**: Interactive code exploration tools

#### 5. Share Insights (3 minutes)
- **Title**: "Share Your Insights"
- **Content**: Collaboration and sharing features
- **Goal**: Introduce team collaboration
- **UI Elements**: Sharing and export interfaces

#### 6. Invite Team (2 minutes)
- **Title**: "Invite Your Team"
- **Content**: Team management and user invitations
- **Goal**: Encourage platform adoption
- **UI Elements**: Team invitation interface

### Onboarding Triggers

Onboarding automatically starts when:
- User creates a new account
- User logs in for the first time
- Administrator enables onboarding for existing users
- User manually requests onboarding restart

### Progress Tracking

- **Completion Status**: Tracks completion of each step
- **Time Tracking**: Monitors time spent on each step
- **Skip Options**: Allows users to skip steps they find unnecessary
- **Reset Capability**: Enables users to restart onboarding

## Tutorial System

### Available Tutorials

#### Quick Start Tutorial
- **Target Audience**: New users, developers
- **Difficulty**: Beginner
- **Duration**: 15 minutes
- **Steps**:
  1. Connect Repository - Repository integration setup
  2. First Query - Basic AI query usage
  3. Explore Results - Understanding query responses

#### Advanced Queries Tutorial
- **Target Audience**: Developers, analysts
- **Difficulty**: Intermediate
- **Duration**: 25 minutes
- **Steps**:
  1. Multi-Repository Queries - Cross-repo analysis
  2. Advanced Search Patterns - Complex query techniques
  3. Custom Prompts - Tailored AI interactions

#### Code Analysis Tutorial
- **Target Audience**: Architects, senior developers
- **Difficulty**: Intermediate
- **Duration**: 20 minutes
- **Steps**:
  1. Architecture Overview - System structure analysis
  2. Dependency Mapping - Service and API relationships
  3. Security Analysis - Vulnerability detection

#### Team Collaboration Tutorial
- **Target Audience**: Team leads, managers
- **Difficulty**: Beginner
- **Duration**: 15 minutes
- **Steps**:
  1. Sharing Insights - Result sharing and collaboration
  2. Team Management - User and permission management
  3. Workflow Integration - CI/CD and tool integration

### Tutorial Features

#### Progress Tracking
- **Step Completion**: Individual step progress tracking
- **Time Spent**: Automatic time tracking per tutorial
- **Attempts**: Tracks multiple attempts at tutorials
- **Scoring**: Performance metrics for interactive tutorials

#### Interactive Elements
- **Action Prompts**: Guided UI interactions
- **Code Examples**: Practical code snippets and queries
- **Visual Aids**: Screenshots, diagrams, and animations
- **Validation**: Checks for correct user actions

#### Adaptive Learning
- **Difficulty Adjustment**: Content adapts to user skill level
- **Personalized Pace**: Users can skip or repeat sections
- **Progress-Based Recommendations**: Suggests next tutorials based on completion

## API Endpoints

### Onboarding Endpoints

#### Get Onboarding Status
```http
GET /api/v1/onboarding/status
Authorization: Bearer token

Response:
{
  "has_started": true,
  "current_step": "connect_repo",
  "next_step": "first_query",
  "completed_steps": ["welcome"],
  "progress_percentage": 17,
  "is_complete": false,
  "started_at": "2024-01-15T10:00:00Z",
  "steps": {...}
}
```

#### Start Onboarding
```http
POST /api/v1/onboarding/start
Authorization: Bearer token
```

#### Update Progress
```http
POST /api/v1/onboarding/progress
Authorization: Bearer token
Content-Type: application/json

{
  "step": "connect_repo",
  "completed": true
}
```

#### Skip Onboarding
```http
POST /api/v1/onboarding/skip
Authorization: Bearer token
```

### Tutorial Endpoints

#### Get Available Tutorials
```http
GET /api/v1/onboarding/tutorials?tutorial_type=quick_start&difficulty=beginner
Authorization: Bearer token

Response:
{
  "tutorials": [
    {
      "tutorial_id": "quick-start",
      "title": "Getting Started with TalkToGitLab",
      "description": "...",
      "type": "quick_start",
      "difficulty": "beginner",
      "estimated_time": 15,
      "step_count": 3,
      "is_recommended": true,
      "progress": {
        "current_step": "connect-repo",
        "progress_percentage": 33,
        "is_completed": false
      }
    }
  ],
  "total": 1
}
```

#### Get Tutorial Details
```http
GET /api/v1/onboarding/tutorials/{tutorial_id}
Authorization: Bearer token
```

#### Start Tutorial
```http
POST /api/v1/onboarding/tutorials/{tutorial_id}/start
Authorization: Bearer token
```

#### Update Tutorial Progress
```http
POST /api/v1/onboarding/tutorials/{tutorial_id}/progress
Authorization: Bearer token
Content-Type: application/json

{
  "step_id": "connect-repo",
  "completed": true
}
```

#### Get Tutorial Step
```http
GET /api/v1/onboarding/tutorials/{tutorial_id}/step/{step_id}
Authorization: Bearer token
```

### Analytics Endpoints

#### Get User Checklist
```http
GET /api/v1/onboarding/checklist
Authorization: Bearer token

Response:
{
  "checklist": [
    {
      "id": "onboarding_connect_repo",
      "type": "onboarding",
      "title": "Connect Your First Repository",
      "priority": "high",
      "estimated_time": 5,
      "action_url": "/onboarding/step/connect_repo"
    }
  ],
  "total_items": 1,
  "completed_today": 0
}
```

#### Get Onboarding Analytics
```http
GET /api/v1/onboarding/analytics/overview?days=30
Authorization: Bearer token

Response:
{
  "user_id": "user123",
  "onboarding_completed": true,
  "onboarding_progress": 100,
  "tutorials_completed": 2,
  "tutorials_total": 5,
  "engagement_score": 75,
  "analysis_period_days": 30
}
```

## Frontend Integration

### React Components

#### OnboardingModal
```jsx
import { OnboardingModal } from './components/onboarding/OnboardingModal';

function App() {
  const [showOnboarding, setShowOnboarding] = useState(false);

  return (
    <OnboardingModal
      isOpen={showOnboarding}
      onClose={() => setShowOnboarding(false)}
      onComplete={(step) => handleOnboardingProgress(step)}
    />
  );
}
```

#### TutorialOverlay
```jsx
import { TutorialOverlay } from './components/tutorial/TutorialOverlay';

function QueryInterface() {
  const [currentTutorial, setCurrentTutorial] = useState(null);

  return (
    <div>
      <QueryInput />
      <TutorialOverlay
        tutorial={currentTutorial}
        onStepComplete={(step) => handleTutorialProgress(step)}
        onTutorialComplete={() => setCurrentTutorial(null)}
      />
    </div>
  );
}
```

#### ProgressIndicator
```jsx
import { ProgressIndicator } from './components/shared/ProgressIndicator';

function Dashboard() {
  return (
    <ProgressIndicator
      progress={75}
      label="Onboarding Progress"
      showSteps={true}
      currentStep="first_query"
    />
  );
}
```

### Tutorial Hooks

#### useOnboarding
```jsx
import { useOnboarding } from './hooks/useOnboarding';

function Dashboard() {
  const {
    status,
    startOnboarding,
    updateProgress,
    skipOnboarding
  } = useOnboarding();

  if (!status.has_started) {
    return (
      <WelcomeScreen onStart={startOnboarding} />
    );
  }

  return (
    <MainInterface
      onboardingStatus={status}
      onProgressUpdate={updateProgress}
    />
  );
}
```

#### useTutorial
```jsx
import { useTutorial } from './hooks/useTutorial';

function TutorialPage({ tutorialId }) {
  const {
    tutorial,
    progress,
    startTutorial,
    updateProgress,
    getStep
  } = useTutorial(tutorialId);

  return (
    <TutorialInterface
      tutorial={tutorial}
      progress={progress}
      onStart={startTutorial}
      onStepComplete={updateProgress}
      currentStep={getStep(progress.current_step)}
    />
  );
}
```

### State Management

#### Redux/Zustand Integration
```jsx
// Redux slice for onboarding
const onboardingSlice = createSlice({
  name: 'onboarding',
  initialState: {
    status: null,
    loading: false,
    error: null
  },
  reducers: {
    startOnboarding: (state) => {
      state.loading = true;
    },
    setOnboardingStatus: (state, action) => {
      state.status = action.payload;
      state.loading = false;
    },
    updateProgress: (state, action) => {
      state.status.current_step = action.payload.step;
      state.status.progress_percentage = action.payload.percentage;
    }
  }
});
```

## Analytics and Tracking

### User Engagement Metrics

#### Completion Rates
- **Onboarding Completion**: Percentage of users completing full onboarding
- **Tutorial Completion**: Completion rates per tutorial and step
- **Time to Complete**: Average time spent on onboarding and tutorials
- **Drop-off Points**: Steps where users commonly stop

#### Learning Effectiveness
- **Query Success Rate**: Improvement in successful queries after tutorials
- **Feature Adoption**: Usage of advanced features post-tutorial
- **User Satisfaction**: Feedback and ratings for tutorials
- **Knowledge Retention**: Long-term feature usage patterns

### Analytics Events

#### Onboarding Events
```javascript
// Track onboarding progress
analytics.track('onboarding_started', {
  user_id: 'user123',
  timestamp: Date.now()
});

analytics.track('onboarding_step_completed', {
  user_id: 'user123',
  step: 'connect_repo',
  time_spent: 300,
  timestamp: Date.now()
});
```

#### Tutorial Events
```javascript
// Track tutorial engagement
analytics.track('tutorial_started', {
  tutorial_id: 'quick-start',
  user_id: 'user123',
  attempt: 1
});

analytics.track('tutorial_step_viewed', {
  tutorial_id: 'quick-start',
  step_id: 'connect-repo',
  user_id: 'user123',
  time_spent: 45
});
```

### Reporting Dashboard

#### User Progress Reports
- Individual user onboarding and tutorial progress
- Team-wide adoption metrics
- Feature usage heatmaps
- Learning path effectiveness

#### Content Performance
- Most/least effective tutorials
- Step-by-step engagement analytics
- Content improvement recommendations
- A/B testing results for tutorial variations

## Customization

### Adding New Onboarding Steps

#### Backend Configuration
```python
# Add new step to OnboardingStep enum
class OnboardingStep(str, Enum):
    WELCOME = "welcome"
    CONNECT_REPO = "connect_repo"
    # ... existing steps
    CUSTOM_STEP = "custom_step"

# Update onboarding steps in OnboardingManager
def _get_onboarding_steps(self):
    return {
        # ... existing steps
        OnboardingStep.CUSTOM_STEP: {
            "title": "Custom Step Title",
            "description": "Custom step description",
            "content": {
                "type": "custom",
                "custom_data": "..."
            },
            "estimated_time": 5
        }
    }
```

#### Frontend Integration
```jsx
// Add custom step component
function CustomStep({ onComplete }) {
  return (
    <div className="onboarding-step">
      <h2>Custom Step Title</h2>
      <p>Custom step content...</p>
      <button onClick={onComplete}>Complete</button>
    </div>
  );
}
```

### Creating New Tutorials

#### Tutorial Definition
```python
# Create new tutorial
security_tutorial = Tutorial(
    "security-basics",
    "Security Best Practices",
    "Learn about security features and best practices",
    TutorialType.SECURITY_BASICS,
    difficulty="intermediate",
    estimated_time=20,
    target_audience=["developers", "admins"]
)

# Add steps
security_tutorial.add_step(TutorialStep(
    "access-control",
    "Understanding Access Control",
    "Learn about repository permissions and access levels",
    {
        "type": "interactive",
        "target": "permissions_panel",
        "instructions": [
            "Navigate to repository settings",
            "Review permission levels",
            "Try changing a permission"
        ]
    },
    estimated_time: 8
))
```

#### Frontend Tutorial Component
```jsx
function SecurityTutorial() {
  return (
    <TutorialContainer tutorialId="security-basics">
      <TutorialStep id="access-control">
        <AccessControlDemo />
      </TutorialStep>
      {/* Additional steps */}
    </TutorialContainer>
  );
}
```

### Customizing Recommendations

#### Recommendation Logic
```python
def get_recommended_tutorials(user_id: str):
    """Custom recommendation logic."""
    user_profile = get_user_profile(user_id)

    # Recommend based on user role
    if user_profile.role == "admin":
        return get_admin_tutorials()
    elif user_profile.role == "developer":
        return get_developer_tutorials()

    # Recommend based on onboarding status
    onboarding_status = check_onboarding_completion(user_id)
    if not onboarding_status.is_complete:
        return get_beginner_tutorials()

    # Recommend based on usage patterns
    usage_patterns = analyze_user_usage(user_id)
    return get_personalized_recommendations(usage_patterns)
```

## Best Practices

### Onboarding Design

#### Progressive Disclosure
- Start with core concepts, gradually introduce advanced features
- Use progressive disclosure to avoid overwhelming new users
- Provide clear next steps and expectations

#### Interactive Learning
- Include hands-on exercises and real-world examples
- Use gamification elements (progress bars, achievements)
- Provide immediate feedback for user actions

#### Accessibility
- Ensure all onboarding content is accessible
- Support keyboard navigation and screen readers
- Provide text alternatives for visual content

### Tutorial Creation

#### Clear Objectives
- Define specific learning objectives for each tutorial
- Break complex topics into manageable steps
- Include practical exercises and real examples

#### User Testing
- Test tutorials with actual users from target audience
- Measure completion rates and user feedback
- Iterate based on analytics and user input

#### Content Maintenance
- Regularly update tutorials to reflect UI changes
- Add new tutorials for major feature releases
- Archive outdated tutorials gracefully

### Analytics and Iteration

#### Continuous Improvement
- Monitor completion rates and drop-off points
- A/B test different tutorial approaches
- Gather user feedback through surveys and ratings

#### Data-Driven Decisions
- Use analytics to identify problem areas
- Track feature adoption post-tutorial
- Measure long-term user engagement improvements

#### Privacy Considerations
- Anonymize user data in analytics
- Obtain consent for tracking where required
- Comply with data retention policies

---

*Effective onboarding and tutorials are crucial for user adoption and platform success. Regular testing, analytics, and iteration ensure the learning experience remains effective and engaging.*
