import React, { lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { ToastProvider } from './context/ToastContext';
import ProtectedRoute from './components/ProtectedRoute';
import ScrollToTop from './components/ScrollToTop';
import PageLoader from './components/PageLoader';
import { isNativeApp } from './native/platform';
import NativeBridge from './native/NativeBridge';

// Each page is its own download, so visitors only fetch the code for the page they open.
// After a new deploy, an open tab may ask for a file that no longer exists: reload once to get the new version.
const RELOAD_KEY = 'unipact:chunk-reload';
const reloadFlag = (action) => {
  try {
    if (action === 'check') return sessionStorage.getItem(RELOAD_KEY) === '1';
    if (action === 'set') sessionStorage.setItem(RELOAD_KEY, '1');
    else sessionStorage.removeItem(RELOAD_KEY);
  } catch {
    return true; // storage blocked: never risk a reload loop
  }
  return false;
};

const page = (load, pick = (m) => m.default) => lazy(() =>
  load()
    .then((module) => {
      reloadFlag('clear');
      return { default: pick(module) };
    })
    .catch((error) => {
      if (!reloadFlag('check')) {
        reloadFlag('set');
        window.location.reload();
        return new Promise(() => {});
      }
      throw error;
    })
);

const LandingPage = page(() => import('./pages/LandingPage'));
const LoginPage = page(() => import('./pages/LoginPage'));
const RegisterSplit = page(() => import('./pages/RegisterSplit'));
const CompanyDashboard = page(() => import('./pages/CompanyDashboard'));
const CreateCampaign = page(() => import('./pages/CreateCampaign'));
const ManageCampaign = page(() => import('./pages/ManageCampaign'));
const StudentDashboard = page(() => import('./pages/StudentDashboard'));
const StudentProject = page(() => import('./pages/StudentProject'));
const StudentProjects = page(() => import('./pages/StudentProjects'));
const LearningLibrary = page(() => import('./pages/LearningLibrary'));
const WorkshopCheckIn = page(() => import('./pages/WorkshopCheckIn'));
const QuestDetails = page(() => import('./pages/QuestDetails'));
const QuestBoard = page(() => import('./pages/QuestBoard'));
const SubmitDeliverable = page(() => import('./pages/SubmitDeliverable'));
const AdminDashboard = page(() => import('./pages/AdminDashboard'));
const CompanyRegister = page(() => import('./pages/CompanyRegister'));
const StudentRegister = page(() => import('./pages/StudentRegister'));
const Treasury = page(() => import('./pages/Treasury'));
const StudentProfile = page(() => import('./pages/StudentProfile'));
const ClubProfile = page(() => import('./pages/ClubProfile'));
const ForgotPasswordPage = page(() => import('./pages/ForgotPasswordPage'));
const ResetPasswordPage = page(() => import('./pages/ResetPasswordPage'));
const SettingsPage = page(() => import('./pages/SettingsPage'));
const JoinClubPage = page(() => import('./pages/JoinClubPage'));
const WelcomePage = page(() => import('./pages/WelcomePage'));
const CampusHome = page(() => import('./pages/CampusHome'));
const CampusClubs = page(() => import('./pages/CampusClubs'));
const CampusClubPage = page(() => import('./pages/CampusClubPage'));
const CampusProposeClub = page(() => import('./pages/CampusProposeClub'));
const CampusNews = page(() => import('./pages/CampusNews'));
const CampusApprovals = page(() => import('./pages/CampusApprovals'));
const CampusManage = page(() => import('./pages/CampusManage'));
const CampusProposeActivity = page(() => import('./pages/CampusProposeActivity'));
const CampusActivity = page(() => import('./pages/CampusActivity'));
const CampusCheckIn = page(() => import('./pages/CampusCheckIn'));
const CampusGhocs = page(() => import('./pages/CampusGhocs'));
const CampusDashboard = page(() => import('./pages/CampusDashboard'));
const CampusSurvey = page(() => import('./pages/CampusSurvey'));
const SoftwareDeveloperApplyPage = page(() => import('./pages/ApplyPages'), (m) => m.SoftwareDeveloperApplyPage);
const DigitalMarketingApplyPage = page(() => import('./pages/ApplyPages'), (m) => m.DigitalMarketingApplyPage);
const VerifyEmailPage = page(() => import('./pages/VerifyEmailPage'));
const VerifyUniversityEmailPage = page(() => import('./pages/VerifyUniversityEmailPage'));
const PrivacyPolicyPage = page(() => import('./pages/LegalPages'), (m) => m.PrivacyPolicyPage);
const TermsPage = page(() => import('./pages/LegalPages'), (m) => m.TermsPage);
const ImpactLedgerPage = page(() => import('./pages/ImpactLedgerPage'));
const PaymentReturn = page(() => import('./pages/PaymentReturn'));
const TalentAgreementPage = page(() => import('./pages/AgreementPages'), (m) => m.TalentAgreementPage);
const ClientAgreementPage = page(() => import('./pages/AgreementPages'), (m) => m.ClientAgreementPage);
// Development only: the hero picture's screens laid out flat, to capture as textures for its Blender render
const HeroTextures = import.meta.env.DEV ? page(() => import('./components/home/HeroTextures')) : null;

function App() {
  return (
    <BrowserRouter>
      <ScrollToTop />
      <NativeBridge />
      <ToastProvider>
        <Suspense fallback={<PageLoader />}>
        <Routes>
          {/* === PUBLIC ROUTES === */}
          {/* The "/" path is the default. It MUST point to LandingPage */}
          <Route path="/" element={isNativeApp ? <Navigate to="/login" replace /> : <LandingPage />} />
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterSplit />} />
          <Route path="/register/company" element={<CompanyRegister />} />
          <Route path="/register/student" element={<StudentRegister />} />
          <Route path="/register/club" element={<StudentRegister />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/join-club" element={<JoinClubPage />} />
          <Route path="/welcome" element={<WelcomePage />} />
          <Route path="/apply-software-developer" element={<SoftwareDeveloperApplyPage />} />
          <Route path="/apply-digital-marketing" element={<DigitalMarketingApplyPage />} />
          <Route path="/verify-email" element={<VerifyEmailPage />} />
          <Route path="/verify-university-email" element={<VerifyUniversityEmailPage />} />
          <Route path="/privacy" element={<PrivacyPolicyPage />} />
          {/* Workshop check-in (from the QR code on the day) and the feedback form after */}
          <Route path="/w/:code" element={<WorkshopCheckIn />} />
          <Route path="/w/:code/feedback" element={<WorkshopCheckIn mode="feedback" />} />
          <Route path="/terms" element={<TermsPage />} />
          <Route path="/agreements/talent" element={<TalentAgreementPage />} />
          <Route path="/agreements/client" element={<ClientAgreementPage />} />
          {/* Verified Impact Ledger: public once published, previewable by its student/client/admin */}
          <Route path="/ledger/:slug" element={<ImpactLedgerPage />} />

          {/* === ANY SIGNED-IN USER === */}
          <Route
            path="/settings"
            element={
              <ProtectedRoute>
                <SettingsPage />
              </ProtectedRoute>
            }
          />

          {/* === COMPANY ROUTES === */}
          <Route
            path="/company/dashboard"
            element={
              <ProtectedRoute allowedRole="COMPANY">
                <CompanyDashboard />
              </ProtectedRoute>
            }
          />
          {/* ToyyibPay sends clients back here after their bank */}
          <Route
            path="/payment/return"
            element={
              <ProtectedRoute allowedRole="COMPANY">
                <PaymentReturn />
              </ProtectedRoute>
            }
          />
          <Route
            path="/manage-campaign/:id"
            element={
              <ProtectedRoute allowedRole="COMPANY">
                <ManageCampaign />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campaign/new"
            element={
              <ProtectedRoute allowedRole="COMPANY">
                <CreateCampaign />
              </ProtectedRoute>
            }
          />
          <Route
            path="/company/campaign/:id/manage"
            element={
              <ProtectedRoute allowedRole="COMPANY">
                <ManageCampaign />
              </ProtectedRoute>
            }
          />
          <Route
            path="/company/treasury"
            element={
              <ProtectedRoute allowedRole="COMPANY">
                <Treasury />
              </ProtectedRoute>
            }
          />

          {/* === STUDENT ROUTES === */}
          <Route
            path="/student/dashboard"
            element={
              <ProtectedRoute allowedRole={['STUDENT', 'CLUB']}>
                <StudentDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/projects"
            element={
              <ProtectedRoute allowedRole="STUDENT">
                <StudentProjects />
              </ProtectedRoute>
            }
          />
          <Route
            path="/learning"
            element={
              <ProtectedRoute allowedRole={['STUDENT', 'ADMIN']}>
                <LearningLibrary />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/projects/:id"
            element={
              <ProtectedRoute allowedRole="STUDENT">
                <StudentProject />
              </ProtectedRoute>
            }
          />
          <Route
            path="/quest/deliver/:applicationId"
            element={
              <ProtectedRoute allowedRole={['STUDENT', 'CLUB']}>
                <SubmitDeliverable />
              </ProtectedRoute>
            }
          />
          <Route
            path="/quests"
            element={
              <ProtectedRoute allowedRole={['STUDENT', 'CLUB']}>
                <QuestBoard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/quest/:id"
            element={
              <ProtectedRoute allowedRole={['STUDENT', 'CLUB']}>
                <QuestDetails />
              </ProtectedRoute>
            }
          />
          <Route
            path="/club/profile/:id"
            element={
              <ProtectedRoute allowedRole={['CLUB', 'COMPANY', 'STUDENT']}>
                <ClubProfile />
              </ProtectedRoute>
            }
          />
          <Route
            path="/student/profile/:id"
            element={
              <ProtectedRoute allowedRole={['STUDENT', 'CLUB', 'COMPANY', 'ADMIN']}>
                <StudentProfile />
              </ProtectedRoute>
            }
          />

          {/* === ADMIN ROUTE === */}
          {/* UniPact Campus: staff land here; students and admins with campus roles can open it too */}
          <Route
            path="/campus"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusHome />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/clubs"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusClubs />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/clubs/propose"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusProposeClub />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/clubs/:id"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusClubPage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/clubs/:id/activities/new"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusProposeActivity />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/activities/:id"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusActivity />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/checkin/:code"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusCheckIn />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/ghocs"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusGhocs />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/ghocs/students/:id"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusGhocs />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/dashboard"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusDashboard />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/survey"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusSurvey />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/news"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusNews />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/approvals"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusApprovals />
              </ProtectedRoute>
            }
          />
          <Route
            path="/campus/manage"
            element={
              <ProtectedRoute allowedRole={['STAFF', 'STUDENT', 'ADMIN']} campus>
                <CampusManage />
              </ProtectedRoute>
            }
          />
          <Route
            path="/admin"
            element={
              <ProtectedRoute allowedRole="ADMIN">
                <AdminDashboard />
              </ProtectedRoute>
            }
          />

          {/* Unknown URLs go back to the landing page instead of a blank screen */}
          {HeroTextures && <Route path="/dev/hero-textures" element={<HeroTextures />} />}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </ToastProvider>
    </BrowserRouter>
  );
}

export default App;
