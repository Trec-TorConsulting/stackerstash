import React, { useEffect } from 'react';
import { View, ActivityIndicator, StyleSheet, Platform } from 'react-native';
import {
  NavigationContainer,
  CommonActions,
  createNavigationContainerRef,
  type LinkingOptions,
} from '@react-navigation/native';
import { SafeAreaInsetsContext, useSafeAreaInsets } from 'react-native-safe-area-context';
import { createNativeStackNavigator } from '@react-navigation/native-stack';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { useAuth } from '../context/AuthContext';
import { LoginScreen } from '../screens/auth/LoginScreen';
import { RegisterScreen } from '../screens/auth/RegisterScreen';
import { InviteAcceptScreen } from '../screens/auth/InviteAcceptScreen';
import { ContainersScreen } from '../screens/vault/ContainersScreen';
import { ErrorBoundary } from '../components/ErrorBoundary';
import { OfflineBanner, useOfflineBannerVisible } from '../components/OfflineBanner';
import { OfflineSyncManager } from '../components/OfflineSyncManager';
import { BiometricLockOverlay } from '../components/BiometricLockOverlay';
import { getPendingInviteToken, setPendingInviteToken } from '../services/storage';
import { VaultHomeScreen } from '../screens/vault/VaultHomeScreen';
import { ItemDetailScreen } from '../screens/vault/ItemDetailScreen';
import { ImportCsvScreen } from '../screens/vault/ImportCsvScreen';
import { CaptureScreen } from '../screens/scan/CaptureScreen';
import { ScanReviewScreen } from '../screens/scan/ScanReviewScreen';
import { PortfolioScreen } from '../screens/portfolio/PortfolioScreen';
import { SettingsScreen } from '../screens/settings/SettingsScreen';
import { MoreHubScreen } from '../screens/more/MoreHubScreen';
import { ReportsScreen } from '../screens/more/ReportsScreen';
import {
  AlbumsScreen,
  WantListScreen,
  AlertsScreen,
  DealFinderScreen,
  DealerDeskScreen,
  PosScreen,
  TaxCenterScreen,
  GradingScreen,
  GroupGradingScreen,
  EmergencyScreen,
  VerificationLabScreen,
  SyndicationScreen,
} from '../screens/more/parityScreens';
import { Shield, Camera, PieChart, Settings, LayoutGrid } from 'lucide-react-native';

const Stack = createNativeStackNavigator();
export const navigationRef = createNavigationContainerRef<any>();

/** `stackerstash://invite/:token` (and https://stackerstash.com/invite/:token) -> InviteAcceptScreen */
export const linking: LinkingOptions<any> = {
  prefixes: ['stackerstash://', 'https://stackerstash.com'],
  config: {
    screens: {
      InviteAccept: 'invite/:token',
      Main: {
        screens: {
          VaultTab: {
            screens: {
              ItemDetail: 'item/:id',
            },
          },
          PortfolioTab: 'portfolio',
          ScanTab: {
            // `stackerstash://scan` focuses the tab without wiping ScanReview.
            // `stackerstash://scan/capture` forces a fresh Capture (tooling / Scan Next).
            path: 'scan',
            screens: {
              Capture: 'capture',
              ScanReview: 'review',
            },
          },
        },
      },
    },
  } as NonNullable<LinkingOptions<any>['config']>,
};
const Tab = createBottomTabNavigator();
const VaultStackNav = createNativeStackNavigator();
const ScanStackNav = createNativeStackNavigator();
const MoreStackNav = createNativeStackNavigator();

function VaultStack() {
  return (
    <VaultStackNav.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <VaultStackNav.Screen
        name="VaultHome"
        component={VaultHomeScreen}
        options={{ title: 'My Vault' }}
      />
      <VaultStackNav.Screen
        name="ItemDetail"
        component={ItemDetailScreen}
        options={{ title: 'Collectible Details' }}
      />
      <VaultStackNav.Screen
        name="Containers"
        component={ContainersScreen}
        options={{
          title: 'Storage Containers',
          ...(Platform.OS === 'ios' ? { presentation: 'formSheet' as const } : {}),
        }}
      />
      <VaultStackNav.Screen
        name="ImportCsv"
        component={ImportCsvScreen}
        options={{
          title: 'Import Collection',
          ...(Platform.OS === 'ios' ? { presentation: 'formSheet' as const } : {}),
        }}
      />
    </VaultStackNav.Navigator>
  );
}

function ScanStack() {
  return (
    <ScanStackNav.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <ScanStackNav.Screen
        name="Capture"
        component={CaptureScreen}
        options={{ headerShown: false }}
      />
      <ScanStackNav.Screen
        name="ScanReview"
        component={ScanReviewScreen}
        options={{ title: 'Review & Save' }}
      />
    </ScanStackNav.Navigator>
  );
}

function MoreStack() {
  return (
    <MoreStackNav.Navigator
      screenOptions={{
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <MoreStackNav.Screen name="MoreHub" component={MoreHubScreen} options={{ title: 'More' }} />
      <MoreStackNav.Screen name="Albums" component={AlbumsScreen} options={{ title: 'Albums' }} />
      <MoreStackNav.Screen name="WantList" component={WantListScreen} options={{ title: 'Want List' }} />
      <MoreStackNav.Screen name="Alerts" component={AlertsScreen} options={{ title: 'Alerts' }} />
      <MoreStackNav.Screen name="DealFinder" component={DealFinderScreen} options={{ title: 'Deal Finder' }} />
      <MoreStackNav.Screen name="DealerDesk" component={DealerDeskScreen} options={{ title: 'Dealer Desk' }} />
      <MoreStackNav.Screen name="Pos" component={PosScreen} options={{ title: 'POS' }} />
      <MoreStackNav.Screen name="Reports" component={ReportsScreen} options={{ title: 'Reports' }} />
      <MoreStackNav.Screen name="TaxCenter" component={TaxCenterScreen} options={{ title: 'Tax Center' }} />
      <MoreStackNav.Screen name="Grading" component={GradingScreen} options={{ title: 'Grading' }} />
      <MoreStackNav.Screen
        name="GroupGrading"
        component={GroupGradingScreen}
        options={{ title: 'Group Grading' }}
      />
      <MoreStackNav.Screen name="Emergency" component={EmergencyScreen} options={{ title: 'Emergency Access' }} />
      <MoreStackNav.Screen
        name="VerificationLab"
        component={VerificationLabScreen}
        options={{ title: 'Verification Lab' }}
      />
      <MoreStackNav.Screen
        name="Syndication"
        component={SyndicationScreen}
        options={{ title: 'Syndication' }}
      />
    </MoreStackNav.Navigator>
  );
}

function MainTabs() {
  const insets = useSafeAreaInsets();
  return (
    <Tab.Navigator
      screenOptions={{
        tabBarStyle: {
          backgroundColor: '#0B0F19',
          borderTopColor: '#1E293B',
          minHeight: 60,
          paddingBottom: Math.max(insets.bottom, 8),
          paddingTop: 6,
        },
        tabBarActiveTintColor: '#F59E0B',
        tabBarInactiveTintColor: '#94A3B8',
        headerStyle: { backgroundColor: '#0B0F19' },
        headerTintColor: '#F8FAFC',
        headerTitleStyle: { fontWeight: '700' },
      }}
    >
      <Tab.Screen
        name="VaultTab"
        component={VaultStack}
        options={{
          headerShown: false,
          tabBarLabel: 'Vault',
          tabBarIcon: ({ color, size }) => <Shield color={color} size={size} />,
        }}
      />
      <Tab.Screen
        name="ScanTab"
        component={ScanStack}
        options={{
          headerShown: false,
          tabBarLabel: 'Scan',
          tabBarIcon: ({ color, size }) => <Camera color={color} size={size} />,
        }}
        listeners={({ navigation }) => ({
          tabPress: (e) => {
            // Always open a fresh Capture — soft navigate leaves ScanReview / reverse step on stack.
            e.preventDefault();
            const resetToken = Date.now();
            navigation.dispatch((state) => {
              const scanIndex = state.routes.findIndex((r) => r.name === 'ScanTab');
              if (scanIndex < 0) {
                return CommonActions.navigate({
                  name: 'ScanTab',
                  params: {
                    screen: 'Capture',
                    params: { resetToken },
                  },
                });
              }
              return CommonActions.reset({
                ...state,
                index: scanIndex,
                routes: state.routes.map((route) =>
                  route.name === 'ScanTab'
                    ? {
                        name: 'ScanTab',
                        key: route.key,
                        params: route.params,
                        state: {
                          routes: [
                            {
                              name: 'Capture',
                              params: { resetToken },
                            },
                          ],
                          index: 0,
                        },
                      }
                    : route
                ),
              });
            });
          },
        })}
      />
      <Tab.Screen
        name="PortfolioTab"
        component={PortfolioScreen}
        options={{
          title: 'Portfolio & Spots',
          tabBarLabel: 'Portfolio',
          tabBarIcon: ({ color, size }) => <PieChart color={color} size={size} />,
        }}
      />
      <Tab.Screen
        name="MoreTab"
        component={MoreStack}
        options={{
          headerShown: false,
          tabBarLabel: 'More',
          tabBarIcon: ({ color, size }) => <LayoutGrid color={color} size={size} />,
        }}
      />
      <Tab.Screen
        name="SettingsTab"
        component={SettingsScreen}
        options={{
          title: 'Settings',
          tabBarLabel: 'Settings',
          tabBarIcon: ({ color, size }) => <Settings color={color} size={size} />,
        }}
      />
    </Tab.Navigator>
  );
}

const RootNavigatorInner: React.FC = () => {
  const { user, isLoading, logout } = useAuth();
  const bannerVisible = useOfflineBannerVisible();
  const insets = useSafeAreaInsets();

  // After signing in from an invite deep link, return to the pending invitation.
  useEffect(() => {
    if (!user) return;
    const pending = getPendingInviteToken();
    if (pending && navigationRef.isReady()) {
      setPendingInviteToken(null);
      navigationRef.navigate('InviteAccept', { token: pending });
    }
  }, [user]);

  if (isLoading) {
    return (
      <View style={styles.loadingContainer}>
        <ActivityIndicator size="large" color="#F59E0B" />
      </View>
    );
  }

  return (
    <View style={styles.root}>
      {user ? <OfflineSyncManager /> : null}
      <OfflineBanner />
      <SafeAreaInsetsContext.Provider
        value={bannerVisible ? { ...insets, top: 0 } : insets}
      >
        <NavigationContainer ref={navigationRef} linking={linking}>
          <Stack.Navigator screenOptions={{ headerShown: false }}>
            {user ? (
              <Stack.Screen name="Main" component={MainTabs} />
            ) : (
              <>
                <Stack.Screen name="Login" component={LoginScreen} />
                <Stack.Screen name="Register" component={RegisterScreen} />
              </>
            )}
            <Stack.Screen
              name="InviteAccept"
              component={InviteAcceptScreen}
              options={{
                headerShown: true,
                title: 'Vault Invitation',
                headerStyle: { backgroundColor: '#0B0F19' },
                headerTintColor: '#F8FAFC',
                headerTitleStyle: { fontWeight: '700' },
              }}
            />
          </Stack.Navigator>
        </NavigationContainer>
      </SafeAreaInsetsContext.Provider>
      {user ? <BiometricLockOverlay onSignOut={() => void logout()} /> : null}
    </View>
  );
};

export const RootNavigator: React.FC = () => (
  <ErrorBoundary>
    <RootNavigatorInner />
  </ErrorBoundary>
);

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: '#0B0F19',
  },
  loadingContainer: {
    flex: 1,
    backgroundColor: '#0B0F19',
    justifyContent: 'center',
    alignItems: 'center',
  },
});
